"""Hospital price transparency files (CMS standard charges, schema v2): implant items and implant-DRG rates.

    HC_DATA_DIR=<data folder> python ingest/fetch_hpt.py <system> [--limit N] [--reverse]

Reads $HC_DATA_DIR/raw/hpt/index/<system>.txt (the system's cms-hpt.txt), and for each location streams its
machine-readable file, keeps only
  implant items: revenue code 0275, 0276 or 0278, or a device HCPCS code (C1713-C2899, L8xxx)
  case rates for implant MS-DRGs (joint, spine, cardiac devices, stents, valves)
and writes $HC_DATA_DIR/raw/hpt/rows/<system>/<file>.parquet, one row per item, setting and payer (payer null
for the gross, cash, minimum and maximum row). The raw file is deleted after parsing; the index entry, URL,
byte count and sha256 are logged in $HC_DATA_DIR/raw/hpt/manifest.jsonl. --drugs keeps drug lines instead (HCPCS J, Q and C9000-C96xx codes) and writes to raw/hpt/rows_drugs/<system>/.
JSON (streamed) and CSV (tall and
wide layouts) are both read. Files already parsed are skipped, so the run can be resumed.
"""
import codecs
import csv, hashlib, io, json, os, pathlib, re, sys, time, urllib.request
import duckdb, ijson

DATA = pathlib.Path(os.environ.get("HC_DATA_DIR", pathlib.Path.home() / "hc-data"))
HPT = DATA / "raw" / "hpt"
UA = {"User-Agent": "Mozilla/5.0 (research; public price transparency files)"}
IMPLANT_DRG = {"469", "470", "521", "522", "466", "467", "468", "453", "454", "455", "456", "457", "458", "459", "460",
               "471", "472", "473", "242", "243", "244", "222", "223", "224", "225", "226", "227", "275", "276", "277",
               "246", "247", "248", "249", "321", "322", "266", "267", "216", "217", "218", "219", "220", "221", "001", "002"}
MODE = "drugs" if "--drugs" in sys.argv else "implants"
DRUG_RE = r"^(J[0-9]{4}|Q[0-9]{4}|C9[0-6][0-9][0-9])$"
COLS = ["system", "location", "file", "hospital_name", "state", "last_updated", "description", "cdm", "rc", "hcpcs", "drg",
        "setting", "gross", "cash", "minimum", "maximum", "payer", "plan", "neg_dollar", "neg_pct", "methodology", "notes"]


def num(v):
    try:
        return None if v in (None, "") else float(str(v).replace(",", "").replace("$", ""))
    except ValueError:
        return None


# Keep only the lines the project uses. Whole files are far too large to store for every hospital, and
# most lines are services that aren't studied here.
def keep(codes):
    rc = next((str(c).zfill(4) for c, t in codes if t == "RC"), None)
    hc = next((str(c).upper() for c, t in codes if t in ("HCPCS", "CPT")), None)
    drg = next((str(c).zfill(3) for c, t in codes if t == "MS-DRG"), None)
    cdm = next((str(c) for c, t in codes if t == "CDM"), None)
    implant = (rc in ("0275", "0276", "0278")) or bool(hc and re.match(r"^(C1[789]\d\d|C2[0-8]\d\d|L8\d\d\d)$", hc))
    if MODE == "drugs":
        return bool(hc and re.match(DRUG_RE, hc)), rc, hc, drg, cdm
    return (implant or (drg in IMPLANT_DRG)), rc, hc, drg, cdm


def duck():
    """A DuckDB connection with bounded memory that spills to disk instead of failing on large files."""
    con = duckdb.connect()
    con.execute(f"set memory_limit='{os.environ.get('HPT_MEMORY', '6GB')}'")
    con.execute(f"set temp_directory='{(HPT / 'spill').as_posix()}'")
    return con


TOTAL = {}                                                     # file -> items in the file, for the manifest


def json_items(path):
    """DuckDB parses the whole file natively and keeps only implant and implant-DRG items (much faster than Python)."""
    con = duck()
    p = pathlib.Path(path).as_posix()
    TOTAL[path] = con.execute(f"select len(standard_charge_information) from read_json('{p}', maximum_object_size=4000000000)").fetchall()[0][0]
    meta = dict(zip(("hospital_name", "last_updated_on"), con.execute(
        f"select hospital_name, last_updated_on::varchar from read_json('{p}', maximum_object_size=4000000000)").fetchall()[0]))
    drgs = ",".join("'" + d + "'" for d in IMPLANT_DRG)
    if MODE == "drugs":
        cond = "(x.type in ('HCPCS','CPT') and regexp_matches(upper(x.code::varchar), '" + DRUG_RE + "'))"
    else:
        cond = f"""(x.type = 'RC' and lpad(x.code::varchar, 4, '0') in ('0275','0276','0278'))
              or (x.type in ('HCPCS','CPT') and regexp_matches(upper(x.code::varchar), '^(C1[789][0-9][0-9]|C2[0-8][0-9][0-9]|L8[0-9]{{3}})$'))
              or (x.type = 'MS-DRG' and lpad(x.code::varchar, 3, '0') in ({drgs}))"""
    q = f"""select to_json(it) from (select unnest(standard_charge_information) it from read_json('{p}', maximum_object_size=4000000000))
        where len(list_filter(it.code_information, x -> {cond})) > 0"""
    return meta, [json.loads(r[0]) for r in con.execute(q).fetchall()]


# Try the fast reader first. Hospitals format these files in many ways, so an unusual one falls back to
# a slower, more forgiving parser.
def rows_json(fh, base):
    try:
        meta, items = json_items(fh.name)
    except Exception:                                          # unusual layouts fall back to the streaming parser
        meta, items = {}, None
    if items is None:
        parser = ijson.parse(fh)
        for prefix, event, value in parser:
            if prefix in ("hospital_name", "last_updated_on") and event in ("string", "number"):
                meta[prefix] = value
            if prefix == "standard_charge_information" and event == "start_array":
                break
        items = ijson.items(parser, "standard_charge_information.item")
    for it in items:
        codes = [(c.get("code"), c.get("type")) for c in it.get("code_information", [])]
        ok, rc, hc, drg, cdm = keep(codes)
        if not ok:
            continue
        for sc in it.get("standard_charges", []):
            common = dict(base, hospital_name=meta.get("hospital_name"), state=None, last_updated=meta.get("last_updated_on"),
                          description=it.get("description"), cdm=cdm, rc=rc, hcpcs=hc, drg=drg, setting=sc.get("setting"))
            yield dict(common, gross=num(sc.get("gross_charge")), cash=num(sc.get("discounted_cash")),
                       minimum=num(sc.get("minimum")), maximum=num(sc.get("maximum")), payer=None, plan=None,
                       neg_dollar=None, neg_pct=None, methodology=None, notes=sc.get("additional_generic_notes"))
            for p in sc.get("payers_information", []) or []:
                yield dict(common, gross=None, cash=None, minimum=None, maximum=None, payer=p.get("payer_name"), plan=p.get("plan_name"),
                           neg_dollar=num(p.get("standard_charge_dollar")), neg_pct=num(p.get("standard_charge_percentage")),
                           methodology=p.get("methodology"), notes=p.get("additional_payer_notes"))


def csv_filtered(path):
    """DuckDB reads the CSV (row 3 is the header) and keeps only implant and DRG rows, so Python sees few rows."""
    con = duck()
    con.execute(f"create view v as select * from read_csv('{pathlib.Path(path).as_posix()}', skip=2, header=true, all_varchar=true, "
                "ignore_errors=true, null_padding=true, strict_mode=false, max_line_size=10000000)")
    cols = [r[0] for r in con.execute("describe v").fetchall()]
    low = {c.strip().lower(): c for c in cols}
    conds = []
    for i in range(1, 6):
        code, typ = low.get(f"code|{i}"), low.get(f"code|{i}|type")
        if code and typ and MODE == "drugs":
            conds.append(f"""(upper("{typ}") in ('HCPCS','CPT') and regexp_matches(upper("{code}"), '{DRUG_RE}'))""")
        elif code and typ:
            conds.append(f"""(upper("{typ}") = 'RC' and lpad("{code}", 4, '0') in ('0275','0276','0278'))""")
            conds.append(f"""(upper("{typ}") in ('HCPCS','CPT') and regexp_matches(upper("{code}"), '^(C1[789][0-9][0-9]|C2[0-8][0-9][0-9]|L8[0-9]{{3}})$'))""")
            conds.append(f"""(upper("{typ}") = 'MS-DRG' and lpad("{code}", 3, '0') in ({",".join("'" + d + "'" for d in IMPLANT_DRG)}))""")
    cur = con.execute(f"select * from v where {' or '.join(conds) or 'false'}")
    names = [c.strip().lower() for c in cols]
    for row in cur.fetchall():
        yield dict(zip(names, row))


# Two layouts are allowed: one row per payer, or one column per payer. Both come out in the same shape,
# so nothing later needs to know which was used.
def rows_csv(fh, base):
    text = io.TextIOWrapper(fh, encoding="utf-8-sig", errors="replace", newline="")
    head = next(csv.reader([text.readline()])); vals = next(csv.reader([text.readline()]))
    meta = dict(zip([h.strip().lower() for h in head], vals))
    fieldnames = [(k or "").strip().lower() for k in next(csv.reader([text.readline()]))]
    class rdr: pass
    rdr.fieldnames = fieldnames
    source = csv_filtered(fh.name)
    # wide layout: payer and plan sit in the column names; parse them once from the header
    wide = [(k, m.group(1), m.group(2), m.group(3)) for k in rdr.fieldnames
            if (m := re.match(r"standard_charge\|(.+?)\|(.+?)\|negotiated_(dollar|percentage)$", k))]
    for r in source:
        r = {k: ("" if v is None else v) for k, v in r.items()}
        codes = []
        for i in range(1, 6):
            if r.get(f"code|{i}"):
                codes.append((r[f"code|{i}"], (r.get(f"code|{i}|type") or "").upper()))
        ok, rc, hc, drg, cdm = keep(codes)
        if not ok:
            continue
        common = dict(base, hospital_name=meta.get("hospital_name"), state=None, last_updated=meta.get("last_updated_on"),
                      description=r.get("description"), cdm=cdm, rc=rc, hcpcs=hc, drg=drg, setting=r.get("setting"))
        if "payer_name" in r:                                  # tall layout: one payer per row
            yield dict(common, gross=num(r.get("standard_charge|gross")), cash=num(r.get("standard_charge|discounted_cash")),
                       minimum=num(r.get("standard_charge|min")), maximum=num(r.get("standard_charge|max")),
                       payer=r.get("payer_name") or None, plan=r.get("plan_name") or None,
                       neg_dollar=num(r.get("standard_charge|negotiated_dollar")), neg_pct=num(r.get("standard_charge|negotiated_percentage")),
                       methodology=r.get("standard_charge|methodology") or None,
                       notes=r.get("additional_payer_notes") or r.get("additional_generic_notes") or None)
        else:                                                  # wide layout: payer|plan in the column names
            yield dict(common, gross=num(r.get("standard_charge|gross")), cash=num(r.get("standard_charge|discounted_cash")),
                       minimum=num(r.get("standard_charge|min")), maximum=num(r.get("standard_charge|max")),
                       payer=None, plan=None, neg_dollar=None, neg_pct=None, methodology=None)
            for k, payer, plan, kind in wide:
                v = r.get(k)
                if v:
                    yield dict(common, gross=None, cash=None, minimum=None, maximum=None, payer=payer, plan=plan,
                               neg_dollar=num(v) if kind == "dollar" else None, neg_pct=num(v) if kind == "percentage" else None,
                               methodology=r.get(f"standard_charge|{payer}|{plan}|methodology"), notes=r.get(f"additional_payer_notes|{payer}|{plan}"))


def index_entries(system):
    out, cur = [], {}
    for line in (HPT / "index" / f"{system}.txt").read_text(encoding="utf-8", errors="replace").splitlines():
        if ":" not in line:
            continue
        k, v = line.split(":", 1); k, v = k.strip().lower(), v.strip()
        if k == "location-name":
            if cur.get("mrf-url"): out.append(cur)
            cur = {"location": v}
        elif k in ("mrf-url", "source-page-url"):
            cur[k] = v.split("?")[0] if ("?target=" in v or k == "source-page-url") else v
    if cur.get("mrf-url"): out.append(cur)
    return out


# One file at a time: download, keep the useful rows, delete the original. Finished files are skipped,
# so a long run can stop and resume, and failures are logged rather than hidden.
def main(system, limit=None, reverse=False):
    out_dir = HPT / ("rows_drugs" if MODE == "drugs" else "rows") / system; out_dir.mkdir(parents=True, exist_ok=True)
    seen = set()
    entries = index_entries(system)[:limit]
    for e in (entries[::-1] if reverse else entries):          # --reverse: a second worker meets the first in the middle
        url = e["mrf-url"]; name = url.rstrip("/").split("/")[-1]
        dest = out_dir / (re.sub(r"[^A-Za-z0-9_.-]", "_", name) + ".parquet")
        if url in seen or dest.exists():
            continue
        seen.add(url)
        tmp = HPT / "tmp" / f"{os.getpid()}_{name}"; tmp.parent.mkdir(exist_ok=True)
        t0 = time.time(); sha = hashlib.sha256(); size = 0
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=600) as r, open(tmp, "wb") as f:
                while chunk := r.read(1 << 20):
                    f.write(chunk); sha.update(chunk); size += len(chunk)
            base = {"system": system, "location": e["location"], "file": name}
            with open(tmp, "rb") as fh:
                head = fh.read(4)
            if head[:2] == b"PK":                              # zipped file: unpack the largest member
                import zipfile
                with zipfile.ZipFile(tmp) as z:
                    mem = max(z.infolist(), key=lambda i: i.file_size)
                    inner = tmp.with_name(tmp.name + "_" + re.sub(r"[^A-Za-z0-9_.-]", "_", mem.filename.split("/")[-1]))
                    with z.open(mem) as src, open(inner, "wb") as dst:
                        while chunk := src.read(1 << 20):
                            dst.write(chunk)
                tmp.unlink(); tmp = inner
                with open(tmp, "rb") as fh:
                    head = fh.read(4)
            is_json = head.lstrip(b"\xef\xbb\xbf \r\n\t")[:1] in (b"{", b"[")
            with open(tmp, "rb") as fh:
                if fh.read(3) != codecs.BOM_UTF8:            # skip a UTF-8 byte-order mark; the JSON parser rejects it
                    fh.seek(0)
                rows = list((rows_json if is_json else rows_csv)(fh, base))
        except Exception as ex:                                # one bad file does not stop the run
            print(f"FAILED {e['location']}: {type(ex).__name__}: {str(ex)[:150]}".encode("ascii", "replace").decode(), flush=True)
            with open(HPT / "FAILED_FILES.log", "a", encoding="utf-8") as fl:
                fl.write(chr(9).join([time.strftime("%Y-%m-%d %H:%M"), system, e["location"], url, f"{type(ex).__name__}: {str(ex)[:300]}"]) + chr(10))
            tmp.unlink(missing_ok=True); continue
        stage = tmp.with_suffix(".rows.csv")                   # one bulk load; row-by-row inserts took minutes per file
        with open(stage, "w", encoding="utf-8", newline="") as sf:
            w = csv.writer(sf); w.writerow(COLS); w.writerows([[r.get(c) for c in COLS] for r in rows])
        types = {c: ("DOUBLE" if c in ('gross', 'cash', 'minimum', 'maximum', 'neg_dollar', 'neg_pct') else "VARCHAR") for c in COLS}
        con = duck()
        con.execute(f"copy (select * from read_csv('{stage.as_posix()}', header=true, columns={types}, quote='\"', escape='\"', max_line_size=10000000)) "
                    f"to '{dest.as_posix()}' (format parquet, compression zstd)")
        con.close(); tmp.unlink(missing_ok=True); stage.unlink(missing_ok=True)
        with open(HPT / "manifest.jsonl", "a", encoding="utf-8") as m:
            m.write(json.dumps({"system": system, "location": e["location"], "url": url, "bytes": size, "sha256": sha.hexdigest(),
                                "items_total": TOTAL.get(str(tmp)), "rows_kept": len(rows), "mode": MODE, "retrieved": time.strftime("%Y-%m-%d")}) + "\n")
        print(f"{e['location'][:45]:45} {size / 1e6:7.1f} MB  kept {len(rows):7d} rows  {time.time() - t0:5.0f}s", flush=True)


if __name__ == "__main__":
    a = sys.argv[1:]
    main(a[0], int(a[a.index("--limit") + 1]) if "--limit" in a else None, "--reverse" in a)
