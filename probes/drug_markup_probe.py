"""What hospitals charge insurers for drugs, as a multiple of Medicare's average sales price (ASP).

    HC_DATA_DIR=<data folder> python -I probes/drug_markup_probe.py [--top N]

Rates: hospital price transparency files, drug lines (ingest/fetch_hpt.py --drugs -> raw/hpt/rows_drugs).
Cost anchor: CMS quarterly Part B payment limit files (raw/drugs/asp_x); ASP per HCPCS unit = payment limit / 1.06.
Drug list: Medicare Part B spending by drug, 2024 (raw/drugs/partb/partb_spending_2024.csv).

Units are the main trap: a hospital may post a rate per HCPCS billing unit (e.g. per 1 mg) or per vial. Each rate is
read both ways (per unit, and per the package size in its own description divided by the HCPCS unit) and kept only
when exactly one reading lands in a plausible band (0.3x to 40x ASP). The share dropped is printed.
"""
import collections
import importlib.util
import os
import pathlib
import re
import sys

import duckdb
import numpy as np

HERE = pathlib.Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location("t10", HERE / "drug_fragility_probe.py")
t10 = importlib.util.module_from_spec(spec)
spec.loader.exec_module(t10)
DATA = pathlib.Path(os.environ.get("HC_DATA_DIR", pathlib.Path.home() / "hc-data"))
LO, HI = 0.3, 40.0
UNIT = {"MG": ("mass", 1.0), "MCG": ("mass", 1e-3), "G": ("mass", 1e3), "GM": ("mass", 1e3), "GRAM": ("mass", 1e3),
        "UNIT": ("unit", 1.0), "UNITS": ("unit", 1.0), "U": ("unit", 1.0), "IU": ("unit", 1.0), "ML": ("vol", 1.0), "MEQ": ("meq", 1.0)}


def amount(text):
    """Total drug in the package named in a description, as (kind, amount in base units).
    '10MG/ML 10ML' -> 100 mg; '50MG/2ML' -> 50 mg; otherwise the first 'number unit'."""
    if not text:
        return None
    t = text.upper().replace(",", "")
    u = r"(MCG|MG|GM|GRAM|G|UNITS|UNIT|IU|U|MEQ)"
    m = re.search(r"(\d+(?:\.\d+)?)\s*" + u + r"\s*/\s*ML", t)          # concentration per mL
    if m:
        vol = re.search(r"(?<![/\d.])(\d+(?:\.\d+)?)\s*ML", t[m.end():])
        if vol:
            k, f = UNIT[m.group(2)]
            return k, float(m.group(1)) * f * float(vol.group(1))
        return None  # a concentration with no volume does not give the package size
    m = re.search(r"(\d+(?:\.\d+)?)\s*" + u + r"", t)
    if not m:
        return None
    k, f = UNIT[m.group(2)]
    return k, float(m.group(1)) * f


def ptype(payer, plan):
    t = f"{payer or ''} {plan or ''}".lower()
    if not payer:
        return None
    if "medicaid" in t or "ahcccs" in t or "medi-cal" in t or "medical " in t:
        return "medicaid"
    if "medicare" in t or "advantage" in t or "mapd" in t or "retiree" in t:
        return "medicare"
    if "exchange" in t or "marketplace" in t or "covered ca" in t:
        return "exchange"
    return "commercial"


def ndc_units():
    """{ndc 5-4-2: HCPCS billing units in one item (vial, syringe)} from the latest ASP NDC-HCPCS crosswalk."""
    import glob
    out = {}
    for f in sorted(glob.glob(str(DATA / "raw" / "drugs" / "asp_x" / "*crosswalk*" / "*508*ASP NDC-HCPCS*.csv")) +
                    glob.glob(str(DATA / "raw" / "drugs" / "asp_x" / "*crosswalk*" / "*508*asp ndc-hcpcs*.csv"))):
        try:
            hdr, rows = t10.read_rows(f, lambda c: c.upper().startswith("HCPCS") or c.upper().endswith("_CODE"))
        except ValueError:
            continue
        ix = {h.upper().strip(): i for i, h in enumerate(hdr)}
        if "NDC2" not in ix and "NDC" not in ix or "BILLUNITS" not in ix:
            continue
        for r in rows:
            try:
                out[r[ix.get("NDC2", ix.get("NDC"))].strip()] = float(r[ix["BILLUNITS"]])
            except (ValueError, IndexError):
                pass
    return out


def asp_by_quarter():
    files = t10.asp_dirs("p")
    out = {}
    for (y, mo), path in files.items():
        out[(y, mo)] = t10.prices(path)
    return out


def pick_quarter(qs, last_updated):
    """Latest ASP quarter starting on or before the file's update date; else the earliest after it."""
    keys = sorted(qs)
    m = re.match(r"(\d{4})-(\d{2})", last_updated or "")
    if not m:
        return keys[-1]
    y, mo = int(m.group(1)), int(m.group(2))
    before = [k for k in keys if k <= (y, mo)]
    return before[-1] if before else keys[0]


def main(top=25):
    con = duckdb.connect()
    src = f"read_parquet('{(DATA / 'raw' / 'hpt' / 'rows_drugs').as_posix()}/*/*.parquet', union_by_name=true)"
    rows = con.execute(f"""select system, coalesce(location, hospital_name), file, last_updated, description, hcpcs, lower(setting), gross, payer, plan,
                                  neg_dollar, methodology, notes from {src}""").fetchall()
    qs = asp_by_quarter()
    global NDCU
    NDCU = ndc_units()
    print(f"NDC package sizes from the crosswalk: {len(NDCU):,}")
    spend = {r[0]: (r[1], r[2], r[3]) for r in con.execute(f"""
        select HCPCS_Cd, Brnd_Name, Gnrc_Name, try_cast(Tot_Spndng_2024 as double)
        from read_csv('{(DATA / 'raw' / 'drugs' / 'partb' / 'partb_spending_2024.csv').as_posix()}', all_varchar=true)""").fetchall()}
    topcodes = [c for c, _ in sorted(((c, v[2] or 0) for c, v in spend.items()), key=lambda x: -x[1])[:top]]

    print(f"price rows {len(rows):,}; hospitals {len({r[1] for r in rows})}; systems {len({r[0] for r in rows})}; "
          f"drug codes {len({r[5] for r in rows})}; payer rows with a dollar rate {sum(1 for r in rows if r[8] and r[10]):,}")
    stats = collections.Counter()
    kept, amb = [], []
    for (sysn, hosp, f, lu, desc, hc, setting, gross, payer, plan, neg, meth, notes) in rows:
        q = pick_quarter(qs, lu)
        a = qs[q].get(hc)
        if not a:
            stats["no ASP for code"] += 1
            continue
        asp = a["limit"] / 1.06
        hu = amount(a["dose"])
        du = amount(desc)
        k = du[1] / hu[1] if hu and du and hu[0] == du[0] and hu[1] > 0 else None
        nm = re.search(r"(?<!\d)(\d{5})-?(\d{4})-?(\d{2})(?!\d)", desc or "")
        if nm and f"{nm.group(1)}-{nm.group(2)}-{nm.group(3)}" in NDCU:
            k = NDCU[f"{nm.group(1)}-{nm.group(2)}-{nm.group(3)}"]
        for kind, val in (("gross", gross), ("neg", neg if payer else None)):
            if not val or val <= 0:
                continue
            r1 = val / asp
            rk = val / (asp * k) if k and k != 1 else None
            ok1 = LO <= r1 <= HI
            okk = rk is not None and LO <= rk <= HI
            if kind == "gross":  # chargemaster prices run far higher; read per package when the per-unit reading is absurd
                ok1, okk = (r1 <= 200), (rk is not None and rk <= 200 and r1 > 200)
            if ok1 and not okk:
                m, basis = r1, "unit"
            elif okk and not ok1:
                m, basis = rk, "package"
            elif ok1 and okk and kind == "neg":
                amb.append(dict(sys=sysn, hosp=hosp, hc=hc, setting=setting, payer=payer, plan=plan, kind=kind, r1=r1, rk=rk, asp=asp,
                                dose=a["dose"], desc=desc, q=q, meth=meth, val=val, file=f, ptype=ptype(payer, plan)))
                continue
            else:
                stats[f"{kind} dropped: {'both readings plausible' if ok1 and okk else 'no plausible reading'}"] += 1
                continue
            stats[f"{kind} kept per {basis}"] += 1
            kept.append(dict(sys=sysn, hosp=hosp, hc=hc, setting=setting, payer=payer, plan=plan, kind=kind, m=m, asp=asp,
                             dose=a["dose"], desc=desc, q=q, meth=meth, val=val, basis=basis, file=f,
                             ptype=ptype(payer, plan)))
    vote = collections.defaultdict(collections.Counter)
    for r in kept:
        if r["kind"] == "neg":
            vote[r["file"]][r["basis"]] += 1
    for r in amb:
        v = vote.get(r["file"])
        if v and v.most_common(1)[0][1] >= 0.8 * sum(v.values()):
            b = v.most_common(1)[0][0]
            kept.append(dict(r, m=r["r1"] if b == "unit" else r["rk"], basis=b))
            stats[f"neg ambiguous, resolved by the file's usual basis ({b})"] += 1
        else:
            stats["neg dropped: both readings plausible, file basis mixed"] += 1
    for k_, v in sorted(stats.items()):
        print(f"  {k_}: {v:,}")

    neg = [r for r in kept if r["kind"] == "neg" and r["setting"] in ("outpatient", "both")]
    print(f"\noutpatient or both-setting negotiated rates kept: {len(neg):,}")
    out = DATA / "raw" / "hpt" / "drug_markup_rows.csv"
    import csv as _csv
    with open(out, "w", newline="", encoding="utf-8") as fh:
        w = _csv.writer(fh)
        cols = ["sys", "hosp", "hc", "setting", "payer", "plan", "ptype", "m", "asp", "val", "basis", "dose", "desc", "meth", "file"]
        w.writerow(cols)
        w.writerows([[r.get(c) for c in cols] for r in neg])
    print(f"wrote {out}")
    v = [r["m"] for r in neg]
    print("multiple of ASP, all drugs, p1 p5 p25 p50 p75 p95 p99:", [round(x, 2) for x in np.percentile(v, [1, 5, 25, 50, 75, 95, 99])])
    for t in ("commercial", "exchange", "medicare", "medicaid"):
        x = [r["m"] for r in neg if r["ptype"] == t]
        if x:
            print(f"  {t}: n {len(x):,}, p25 {np.percentile(x, 25):.2f} median {np.median(x):.2f} p75 {np.percentile(x, 75):.2f} p90 {np.percentile(x, 90):.2f}")
    print("by system:", {s: round(float(np.median([r['m'] for r in neg if r['sys'] == s])), 2) for s in {r['sys'] for r in neg}})

    print(f"\nTOP {top} Part B drugs by 2024 Medicare spending: commercial negotiated rate as a multiple of ASP")
    for c in topcodes:
        rr = [r for r in neg if r["hc"] == c and r["ptype"] == "commercial"]
        name = (spend[c][0] or spend[c][1] or "")[:22]
        if not rr:
            print(f"  {c} {name:22} no rows")
            continue
        ms = sorted(rr, key=lambda r: r["m"])
        lo, hi = ms[0], ms[-1]
        print(f"  {c} {name:22} n {len(rr):5}  hosp {len({r['hosp'] for r in rr}):2}  median {np.median([r['m'] for r in rr]):5.2f}x  "
              f"p10 {np.percentile([r['m'] for r in rr], 10):5.2f}  p90 {np.percentile([r['m'] for r in rr], 90):5.2f}  "
              f"low {lo['m']:.2f} ({lo['payer']}|{lo['plan']} @ {lo['hosp'][:25]})  high {hi['m']:.2f} ({hi['payer']}|{hi['plan']} @ {hi['hosp'][:25]})")

    print("\nwithin one hospital and drug, highest payer rate over lowest (top-25 drugs):")
    spread = []
    by = collections.defaultdict(list)
    for r in neg:
        if r["hc"] in topcodes and r["ptype"] == "commercial":
            by[(r["hosp"], r["hc"])].append(r)
    for (h, c), rr in by.items():
        if len({r["payer"] for r in rr}) >= 3:
            spread.append((max(r["m"] for r in rr) / min(r["m"] for r in rr), h, c))
    print("  hospital-drug pairs with 3+ payers:", len(spread), "; max/min p25 p50 p75 p90:",
          [round(x, 1) for x in np.percentile([s[0] for s in spread], [25, 50, 75, 90])] if spread else None)

    print("\nanomaly check: 10 highest and 10 lowest negotiated multiples, with raw fields")
    for r in sorted(neg, key=lambda r: r["m"])[:10] + sorted(neg, key=lambda r: r["m"])[-10:]:
        print(f"  {r['m']:6.2f}x {r['hc']} {r['dose']:10} asp {r['asp']:9.2f} rate {r['val']:10.2f} per {r['basis']:7} "
              f"{(r['desc'] or '')[:30]:30} {r['payer']}|{(r['plan'] or '')[:20]} @ {r['hosp'][:25]} [{r['meth']}]")

    gr = [r for r in kept if r["kind"] == "gross"]
    if gr:
        print("\nchargemaster (gross) price as a multiple of ASP, p25 p50 p75:", [round(x, 1) for x in np.percentile([r['m'] for r in gr], [25, 50, 75])])


if __name__ == "__main__":
    a = sys.argv[1:]
    main(int(a[a.index("--top") + 1]) if "--top" in a else 25)
