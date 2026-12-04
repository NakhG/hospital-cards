"""Thesis T10: are generic injectables with few makers the ones that go short? And a national watch list.

    HC_DATA_DIR=<data folder> python -I probes/drug_fragility_probe.py [--write]

Sources (all under $HC_DATA_DIR/raw/drugs):
  asp_x/      CMS quarterly ASP NDC-HCPCS crosswalks and payment limit files, October 2014 to October 2026
  ndc/        FDA NDC directory, current (ndctext) and excluded/delisted (ndc_excluded): NDC -> application number
  orange_book FDA Orange Book products.txt (current and discontinued): application -> applicant, ingredient, route
  wayback/    monthly Wayback captures of the FDA drug shortage page (default.cfm), June 2014 onward
  fda_dss/    FDA's current shortage CSV (Drugshortages.cfm), for the present state

Unit: molecule (ingredient, salt words stripped) given as an injectable. Universe: molecules with an injectable
ANDA in the Orange Book and at least one NDC in the crosswalk for the year. Makers = distinct Orange Book applicants
behind the NDCs listed (a relabeler's NDC carries the original application, so it collapses to the original);
an NDC with no application found counts its labeler. Tests are fixed in THESIS_LOG.md T10.
With --write, saves site/data/drugs/fragility.json.
"""
import os, sys, re, io, csv, glob, gzip, json, html, pathlib, collections, urllib.parse, datetime
import numpy as np

DATA = pathlib.Path(os.environ.get("HC_DATA_DIR", pathlib.Path.home() / "hc-data")) / "raw" / "drugs"
OUT = pathlib.Path(__file__).resolve().parent.parent / "site" / "data" / "drugs" / "fragility.json"
rng = np.random.default_rng(10)
GZ = bytes([0x1f, 0x8b])
MONTHS = {m: i for i, m in enumerate("january february march april may june july august september october november december".split(), 1)}

# ---------------------------------------------------------------- names
SALT = set("""HYDROCHLORIDE HCL DIHYDROCHLORIDE SULFATE CITRATE MESYLATE TARTRATE BITARTRATE BESYLATE MALEATE FUMARATE
HYDROBROMIDE MONOHYDRATE DIHYDRATE TRIHYDRATE PENTAHYDRATE HEPTAHYDRATE ANHYDROUS USP PF LIPOSOMAL LYOPHILIZED FOR RDNA ORIGIN PERCENT""".split())
CATION = {"SODIUM", "POTASSIUM", "CALCIUM", "MAGNESIUM", "DISODIUM", "MEGLUMINE", "TROMETHAMINE", "LYSINE"}
FORMWORDS = re.compile(r"\b(injection|injectable|for injection|infusion|in plastic container|premix(ed)?|single[- ]dose|multi[- ]dose|vials?|"
                       r"preservative[- ]free|emulsion|suspension|solution|concentrate|powder|lyophilized|extended[- ]release|"
                       r"intravenous|intramuscular|subcutaneous|ophthalmic|oral|tablets?|capsules?|kit|syringes?|prefilled|cartridges?|"
                       r"bags?|ampules?|ampuls?|usp|u\.s\.p\.|sterile|for|and? ?dextrose|w/)\b", re.I)
INJ_ROUTE = re.compile(r"INJECT|INTRAVENOUS|INTRAMUSCULAR|SUBCUTANEOUS|INTRATHECAL|EPIDURAL|INTRA-?ARTICULAR|INTRADERMAL|INTRAVITREAL|"
                       r"INTRACAVERNOUS|INTRALESIONAL|INFILTRATION|PERINEURAL|INTRA-?ARTERIAL|INTRAOCULAR|INTRACARDIAC|INTRAPERITONEAL|INTRAPLEURAL|"
                       r"CAUDAL|SPINAL|NERVE BLOCK")  # intravesical (bladder) products are not injections


def mol_part(s):
    s = re.sub(r"\(.*?\)", " ", s.upper())
    s = re.sub(r"\b(IN|WITH)\s+(\d+(\.\d+)?%?\s*)?(DEXTROSE|SODIUM CHLORIDE|WATER|PLASTIC).*$", " ", s)
    w = [x for x in re.split(r"[^A-Z0-9-]+", s) if x and not re.fullmatch(r"\d.*|MG|ML|MCG|UNITS?|G", x)]
    w = [x for x in w if x not in SALT]
    if len(w) > 1:  # a cation is a salt only when it follows the base: "heparin sodium", not "sodium bicarbonate"
        w = [w[0]] + [x for x in w[1:] if x not in CATION]
    return " ".join(w)


def mol_key(s):
    """Normalized molecule key; combinations sorted and joined with '+'."""
    parts = re.split(r";|\s+AND\s+|\s*/\s*|,\s*(?=[A-Z])", s.upper())
    keys = sorted({k for k in (mol_part(p) for p in parts) if k})
    return "+".join(keys)


def shortage_key(name):
    """FDA shortage page names look like 'Bupivacaine Hydrochloride Injection' or 'Amino Acids'. Returns (key, form)."""
    n = html.unescape(urllib.parse.unquote_plus(name)).strip()
    low = n.lower()
    form = ("inj" if re.search(r"inject|infusion|intravenous|parenteral|\biv\b|vial|premix|in dextrose|in sodium chloride|emulsion|lipid|for injection", low)
            else "oral" if re.search(r"tablet|capsule|oral|chewable|syrup|elixir", low)
            else "other" if re.search(r"ophthalmic|inhal|topical|cream|ointment|nasal|otic|patch|suppositor|rectal|vaginal|irrigat|dental|lozenge|gel\b", low)
            else "unk")
    base = re.sub(r"\(.*?\)", " ", n)
    base = re.split(r", usp\b|, for| injection| injectable| for injection| infusion| tablets?| capsules?| oral| ophthalmic| solution| suspension| emulsion| powder| concentrate", base, flags=re.I)[0]
    return mol_key(base), form, n


# ---------------------------------------------------------------- Orange Book and NDC directory
RAWNAME = collections.defaultdict(collections.Counter)  # molecule key -> Orange Book ingredient spellings, for display


def load_ob():
    apps, inj_anda = {}, collections.defaultdict(set)
    with open(DATA / "orange_book" / "x" / "products.txt", encoding="latin-1") as f:
        r = csv.reader(f, delimiter="~"); next(r)
        for row in r:
            ing, dfr, trade, appl, _, atype, ano = row[:7]
            full = row[13] if len(row) > 13 else appl
            route = dfr.split(";")[-1]
            k = mol_key(ing)
            a = apps.setdefault((atype, ano), dict(applicant=appl.strip(), full=full.strip(), keys=set(), inj=False))
            a["keys"].add(k); a["inj"] |= bool(INJ_ROUTE.search(route))
            if atype == "A" and INJ_ROUTE.search(route): inj_anda[k].add(ano); RAWNAME[k][ing.strip()] += 1
    return apps, inj_anda


def ndc9(p):
    a, b = (p.split("-") + [""])[:2]
    return a.zfill(5) + "-" + b.zfill(4)


def load_ndc():
    m = {}
    for fn in ("ndc_excluded/Products_excluded.txt", "ndctext/product.txt"):  # current overrides excluded
        with open(DATA / "ndc" / fn, encoding="latin-1") as f:
            r = csv.DictReader(f, delimiter="\t")
            for row in r:
                app = (row.get("APPLICATIONNUMBER") or "").strip().upper()
                mt = re.match(r"(ANDA|NDA|BLA)\s*0*(\d+)", app)
                m[ndc9(row["PRODUCTNDC"])] = dict(app=(("A" if mt.group(1) == "ANDA" else "N"), mt.group(2).zfill(6)) if mt and mt.group(1) != "BLA" else None,
                                                  bla=bool(mt and mt.group(1) == "BLA"), cat=row.get("MARKETINGCATEGORYNAME", ""),
                                                  subst=row.get("SUBSTANCENAME") or "", route=row.get("ROUTENAME") or "", labeler=row.get("LABELERNAME") or "",
                                                  end=row.get("ENDMARKETINGDATE") or "", start=row.get("STARTMARKETINGDATE") or "", flag=row.get("NDC_EXCLUDE_FLAG") or "", cert=row.get("LISTING_RECORD_CERTIFIED_THROUGH") or "",
                                                  current=fn.startswith("ndctext"))
    return m


def ndcdir_makers(ndc, apps, inj_anda, y):
    """Secondary, not pre-registered: makers per injectable-ANDA molecule from NDC directory listing dates on 1 July of y.
    Covers drugs with no Part B billing code (rocuronium, most IV fluids). Listings can outlive actual sales."""
    d = f"{y}0701"; M = collections.defaultdict(set)
    for n9, r in ndc.items():
        if not r["app"] or r["app"] not in apps or not r["start"] or r["start"] > d: continue
        end = r["end"] or (r["cert"] if r["flag"] in ("I", "E", "U") else "")
        if end and end <= d: continue
        a = apps[r["app"]]
        if not a["inj"]: continue
        for k in a["keys"]:
            if k in inj_anda: M[k].add(parent(a["full"] or a["applicant"]))
    return {k: len(v) for k, v in M.items()}


def parent(name):
    w = re.sub(r"[^A-Z ]", " ", name.upper()).split()
    w = [x for x in w if x not in {"THE", "PHARMS", "PHARMA", "PHARMACEUTICALS", "PHARMACEUTICAL", "INC", "LLC", "USA", "US", "CORP", "LTD", "CO", "LABS"}]
    if not w: return name.upper()
    two = " ".join(w[:2])
    # companies under one owner by 2026 (acquisitions and renames); first word is the parent otherwise
    for pre, par in (("AMERICAN REGENT", "AMERICAN REGENT"), ("LUITPOLD", "AMERICAN REGENT"), ("AMERICAN PHARMACEUTICAL", "FRESENIUS"),
                     ("APP", "FRESENIUS"), ("HOSPIRA", "PFIZER"), ("PHARMACIA", "PFIZER"), ("WYETH", "PFIZER"), ("WEST", "HIKMA"),
                     ("ACTAVIS", "TEVA"), ("WATSON", "TEVA"), ("MYLAN", "VIATRIS"), ("BEDFORD", "HIKMA"), ("BEN VENUE", "BOEHRINGER"),
                     ("BAXALTA", "TAKEDA"), ("SHIRE", "TAKEDA"), ("ONYX", "AMGEN"), ("PAR", "ENDO"), ("JHP", "ENDO"), ("ABRAXIS", "BRISTOL"),
                     ("CELGENE", "BRISTOL"), ("SAGENT", "SAGENT"), ("SANDOZ", "SANDOZ")):
        if two.startswith(pre): return par
    return two if w[0] in {"DR", "PH", "ACS", "GENERAL", "NATIONAL", "UNITED", "NOVA", "AMERICAN", "INTERNATIONAL", "GLOBAL"} else w[0]


# ---------------------------------------------------------------- CMS ASP files
def pick(d, want):
    fs = [f for f in glob.glob(str(d / "*.csv")) if re.search(want, os.path.basename(f), re.I)
          and not re.search(r"NOC|AWP|OPPS|PrEP|COVID|Introduction|Not Payable|vaccine", os.path.basename(f), re.I)]
    return fs[0] if fs else None


def asp_dirs(kind):
    """{(year, month): csv path} for crosswalks (kind='x') or payment limit files (kind='p')."""
    out = {}
    for d in (DATA / "asp_x").iterdir():
        n = d.name.lower()
        is_x = "crosswalk" in n
        if (kind == "x") != is_x: continue
        y = int(re.search(r"20\d\d", n).group()); mo = next(v for k, v in MONTHS.items() if k in n)
        f = pick(d, r"crosswalk" if is_x else r"pricing file|payment limit file")
        if f: out[(y, mo)] = f
    return out


def read_rows(path, header_test):
    with open(path, encoding="latin-1", newline="") as f:
        rows = list(csv.reader(f))
    for i, r in enumerate(rows):
        if r and header_test(r[0].strip()):
            return [x.strip() for x in r], rows[i + 1:]
    raise ValueError(path)


def crosswalk(path):
    hdr, rows = read_rows(path, lambda c: bool(re.fullmatch(r"_?\d{4}_CODE|HCPCS.*", c, re.I)))
    ix = {h.upper(): i for i, h in enumerate(hdr)}
    out = []
    for r in rows:
        if len(r) < 5 or not r[0].strip(): continue
        ndc = r[ix.get("NDC2", ix.get("NDC"))].strip()
        if not re.fullmatch(r"\d{5}-\d{4}-\d{2}", ndc): continue
        out.append(dict(code=r[0].strip(), desc=r[1].strip(), labeler=r[ix["LABELER NAME"]].strip(), ndc=ndc, ndc9=ndc[:10],
                        drug=r[ix["DRUG NAME"]].strip(), dose=r[ix["HCPCS DOSAGE"]].strip()))
    return out


def prices(path):
    hdr, rows = read_rows(path, lambda c: c.upper().startswith("HCPCS"))
    ix = {h.upper(): i for i, h in enumerate(hdr)}
    out = {}
    for r in rows:
        if len(r) < 4 or not r[0].strip(): continue
        try: out[r[0].strip()] = dict(limit=float(r[ix["PAYMENT LIMIT"]]), dose=r[ix["HCPCS CODE DOSAGE"]].strip(), desc=r[1].strip(),
                                       note=(r[ix["NOTES"]].strip() if "NOTES" in ix and ix["NOTES"] < len(r) else ""))
        except (ValueError, KeyError): pass
    return out


def nearest(files, y, prefer=(7, 4, 10, 1)):
    for mo in prefer:
        if (y, mo) in files: return (y, mo), files[(y, mo)]
    return None, None


# ---------------------------------------------------------------- FDA shortage snapshots (Wayback)
def snapshots():
    """{date: {key: (form, name)}} of entries listed as Current on each capture."""
    snaps = {}
    for f in sorted(glob.glob(str(DATA / "wayback" / "default_*.html")) + glob.glob(str(DATA / "wayback" / "fda_live_*.html"))):
        ts = re.search(r"(?:default|fda_live)_(\d{8})", f).group(1)
        raw = open(f, "rb").read()
        if raw[:2] == GZ: raw = gzip.decompress(raw)  # some Wayback captures are stored gzipped
        txt = raw.decode("utf-8", errors="replace")
        cur = {}
        for m in re.finditer(r"dsp_ActiveIngredientDetails\.cfm\?AI=([^&\"']+)&(?:amp;)?st=c", txt):
            k, form, name = shortage_key(m.group(1))
            if k: cur.setdefault(k, set()).add((form, name))
        if cur: snaps[datetime.date(int(ts[:4]), int(ts[4:6]), int(ts[6:]))] = cur
    # The page has no captures from September 2024 to October 2025; FDA's CSV download was captured in those months.
    # Same list (99 of about 105 names agree in July 2024); used only for months with no page capture.
    months = {(d.year, d.month) for d in snaps}
    for f in sorted(glob.glob(str(DATA / "wayback" / "csv_*.csv"))):
        ts = re.search(r"csv_(\d{8})", f).group(1)
        d = datetime.date(int(ts[:4]), int(ts[4:6]), int(ts[6:]))
        if (d.year, d.month) in months: continue
        raw = open(f, "rb").read()
        if raw[:2] == GZ: raw = gzip.decompress(raw)
        rows = list(csv.reader(io.StringIO(raw.decode("utf-8", errors="replace").lstrip())))
        h = [x.strip() for x in rows[0]]; i, g = h.index("Status"), h.index("Generic Name")
        cur = {}
        for r in rows[1:]:
            if len(r) > i and r[i].strip() == "Current":
                k, form, name = shortage_key(r[g].strip())
                if k: cur.setdefault(k, set()).add((form, name))
        if cur: snaps[d] = cur; months.add((d.year, d.month))
    return snaps


def main():
    write = "--write" in sys.argv
    apps, inj_anda = load_ob()
    ndc = load_ndc()
    xfiles, pfiles = asp_dirs("x"), asp_dirs("p")
    print(f"Orange Book applications {len(apps):,}; molecules with an injectable ANDA {len(inj_anda):,}; NDC products {len(ndc):,}")
    print(f"crosswalk quarters {len(xfiles)}, price quarters {len(pfiles)}")

    # ---- makers per molecule per year
    years = list(range(2015, 2027))
    makers, labelers, code_mol, used_q, joinloss = {}, {}, {}, {}, {}
    detail = {}
    G = collections.defaultdict(set)  # molecules with a generic (ANDA) NDC actually listed in the crosswalk that year
    for y in years:
        q, path = nearest(xfiles, y)
        if not path: print("no crosswalk", y); continue
        used_q[y] = q
        rows = crosswalk(path)
        # molecule of each code: majority Orange Book ingredient among its NDCs (injectable apps only)
        votes = collections.defaultdict(collections.Counter)
        n_tot = n_app = 0
        for r in rows:
            n_tot += 1
            nd = ndc.get(r["ndc9"])
            r["appinfo"] = None
            if nd and nd["app"] and nd["app"] in apps:
                a = apps[nd["app"]]; n_app += 1
                r["appinfo"] = (nd["app"], a)
                for k in a["keys"]: votes[r["code"]][k] += 1
            r["bla"] = bool(nd and nd["bla"])
            r["known"] = nd is not None
        joinloss[y] = dict(rows=n_tot, ndc_found=sum(r["known"] for r in rows), app_found=n_app)
        cm = {c: v.most_common(1)[0][0] for c, v in votes.items()}
        code_mol[y] = cm
        M = collections.defaultdict(set); L = collections.defaultdict(set); D = collections.defaultdict(lambda: collections.defaultdict(set))
        for r in rows:
            k = cm.get(r["code"])
            if not k or k not in inj_anda or r["bla"]: continue
            if r["appinfo"]:
                (at, ano), a = r["appinfo"]
                if k not in a["keys"] or not a["inj"]: continue
                src = parent(a["full"] or a["applicant"])
            else:
                src = parent(r["labeler"])
            M[k].add(src); L[k].add(r["ndc"][:5]); D[k][src].add(r["labeler"])
            if r["appinfo"] and r["appinfo"][0][0] == "A": G[y].add(k)
        makers[y] = {k: len(v) for k, v in M.items()}
        labelers[y] = {k: len(v) for k, v in L.items()}
        detail[y] = D
        print(f"  {y} {q}: {len(rows):,} NDC rows, NDC found {joinloss[y]['ndc_found']/n_tot:.0%}, application found {n_app/n_tot:.0%}; "
              f"universe molecules {len(makers[y])}")

    # ---- shortage snapshots
    snaps = snapshots()
    dates = sorted(snaps)
    print(f"\nshortage captures {len(dates)}: {dates[0]} to {dates[-1]}")
    per_year = collections.Counter(d.year for d in dates)
    print("  captures by year", dict(sorted(per_year.items())))
    short_year = collections.defaultdict(set)   # key -> years listed Current (injectable or unknown form)
    names = collections.defaultdict(set)
    all_inj_keys = collections.Counter()
    for d in dates:
        for k, forms in snaps[d].items():
            fs = {f for f, _ in forms}
            if fs & {"inj", "unk"}:
                short_year[k].add(d.year); all_inj_keys[k] += 1
                names[k] |= {n for _, n in forms}
    universe_all = set().union(*[set(makers[y]) for y in makers])
    matched = {k for k in all_inj_keys if k in universe_all}
    print(f"  injectable (or unformed) shortage names {len(all_inj_keys)}; matched to a universe molecule {len(matched)} ({len(matched)/len(all_inj_keys):.0%})")
    um = sorted(set(all_inj_keys) - matched, key=lambda k: -all_inj_keys[k])
    print("  unmatched, most-listed first:", "; ".join(f"{k} [{all_inj_keys[k]}]" for k in um[:60]))
    first_cap = dates[0]
    left_censored = {k for k in snaps[first_cap]}

    # ---- panel: molecule-year
    panel = []
    for t in range(2015, 2025):
        if t not in makers: continue
        for k, n in makers[t].items():
            sy = short_year.get(k, set())
            if t in sy: continue  # already short at t: not at risk of a new onset
            out = int(bool(sy & {t + 1, t + 2}))
            prior = bool(sy & {t - 1, t - 2, t - 3}) or (k in left_censored and t - 3 <= first_cap.year)
            n2 = makers.get(t - 2, {}).get(k)
            panel.append(dict(gen=k in G[t], gen2=k in G.get(t - 2, set()), k=k, t=t, n=n, lab=labelers[t][k], y=out, prior=prior, d2=(n - n2) if n2 else None))
    P = panel
    print(f"\npanel molecule-years {len(P):,}, molecules {len({p['k'] for p in P})}, outcome rate {np.mean([p['y'] for p in P]):.1%}")

    def bucket(n): return "1" if n == 1 else "2" if n == 2 else "3" if n == 3 else "4+"

    def rate(rows): return (np.mean([r["y"] for r in rows]) if rows else float("nan"), len(rows))

    def rr(rows, fld="n"):
        lo = [r for r in rows if r[fld] <= 2]; hi = [r for r in rows if r[fld] >= 4]
        a, b = rate(lo)[0], rate(hi)[0]
        return a / b if b > 0 else float("nan"), a, b, len(lo), len(hi)

    def boot(rows, fld="n", B=2000):
        by = collections.defaultdict(list)
        for r in rows: by[r["k"]].append(r)
        ks = list(by)
        vals = []
        for _ in range(B):
            s = [r for k in rng.choice(ks, len(ks)) for r in by[k]]
            v = rr(s, fld)[0]
            if np.isfinite(v): vals.append(v)
        return np.percentile(vals, [2.5, 97.5]) if vals else [float('nan')] * 2

    print("\nTEST 2-3: new shortage in t+1..t+2 by makers at t")
    for b in ["1", "2", "3", "4+"]:
        r_, n_ = rate([p for p in P if bucket(p["n"]) == b]); print(f"  {b:>3} makers: {r_:.1%} of {n_}")
    for lab, rows in (("4-5", [p for p in P if 4 <= p["n"] <= 5]), ("6+", [p for p in P if p["n"] >= 6])):
        r_, n_ = rate(rows); print(f"  {lab:>3} makers: {r_:.1%} of {n_}")
    R = rr(P); ci = boot(P)
    print(f"  RR 1-2 vs 4+: {R[0]:.2f} ({R[1]:.1%} vs {R[2]:.1%}; n {R[3]} vs {R[4]}), 95% {ci[0]:.2f} to {ci[1]:.2f}")

    print("\nTEST 4: change in makers t-2..t")
    for lab, f in (("lost 1+", lambda d: d <= -1), ("no change", lambda d: d == 0), ("gained 1+", lambda d: d >= 1)):
        r_, n_ = rate([p for p in P if p["d2"] is not None and f(p["d2"])]); print(f"  {lab:>9}: {r_:.1%} of {n_}")

    print("\nTEST 5: persistence by baseline period")
    for lab, ts in (("2015-2019", range(2015, 2020)), ("2020-2024", range(2020, 2025))):
        s = [p for p in P if p["t"] in ts]; R5 = rr(s); c5 = boot(s, B=1000)
        print(f"  {lab}: RR {R5[0]:.2f} ({R5[1]:.1%} vs {R5[2]:.1%}), 95% {c5[0]:.2f} to {c5[1]:.2f}")

    print("\nTEST 6a: drop molecules listed in the three years before t")
    s = [p for p in P if not p["prior"]]; R6 = rr(s); c6 = boot(s, B=1000)
    print(f"  RR {R6[0]:.2f} ({R6[1]:.1%} vs {R6[2]:.1%}; n {R6[3]} vs {R6[4]}), 95% {c6[0]:.2f} to {c6[1]:.2f}")
    s = [p for p in P if p["gen"]]; R6g = rr(s); c6g = boot(s, B=1000)
    print(f"POST HOC: only molecules with a generic (ANDA) NDC listed at t, {len({p['k'] for p in s})} molecules")
    for b in ["1", "2", "3", "4+"]:
        r_, n_ = rate([p for p in s if bucket(p["n"]) == b]); print(f"  {b:>3} makers: {r_:.1%} of {n_}")
    print(f"  RR {R6g[0]:.2f} ({R6g[1]:.1%} vs {R6g[2]:.1%}; n {R6g[3]} vs {R6g[4]}), 95% {c6g[0]:.2f} to {c6g[1]:.2f}")
    for lab, f in (("lost 1+", lambda d: d <= -1), ("no change", lambda d: d == 0), ("gained 1+", lambda d: d >= 1)):
        r_, n_ = rate([p for p in s if p["d2"] is not None and f(p["d2"])]); print(f"  {lab:>9}: {r_:.1%} of {n_}")
    print("  entry check: molecules already generic at t-2 and not listed in the three years before t")
    s = [p for p in P if p["gen2"] and not p["prior"] and p["d2"] is not None]
    for lab, f in (("lost 1+", lambda d: d <= -1), ("no change", lambda d: d == 0), ("gained 1+", lambda d: d >= 1)):
        r_, n_ = rate([p for p in s if f(p["d2"])]); print(f"  {lab:>9}: {r_:.1%} of {n_}")
    print("TEST 6b: raw labeler count instead of applicants")
    R6b = rr(P, "lab"); c6b = boot(P, "lab", B=1000)
    print(f"  RR {R6b[0]:.2f} ({R6b[1]:.1%} vs {R6b[2]:.1%}; n {R6b[3]} vs {R6b[4]}), 95% {c6b[0]:.2f} to {c6b[1]:.2f}")
    print("TEST 6c: leave one baseline year out")
    print("  " + ", ".join(f"-{t}: {rr([p for p in P if p['t'] != t])[0]:.2f}" for t in range(2015, 2025)))
    print("  by year: " + ", ".join(f"{t}: {rr([p for p in P if p['t'] == t])[0]:.2f}" for t in range(2015, 2025)))

    print("\nSECONDARY (not pre-registered): all injectable-ANDA molecules, makers from NDC directory listing dates")
    ND = {t: ndcdir_makers(ndc, apps, inj_anda, t) for t in range(2013, 2027)}
    inj_short = set(short_year)
    P2 = []
    for t in range(2015, 2025):
        for k, n in ND[t].items():
            sy = short_year.get(k, set())
            if t in sy: continue
            n2 = ND[t - 2].get(k)
            P2.append(dict(k=k, t=t, n=n, lab=n, y=int(bool(sy & {t + 1, t + 2})), prior=bool(sy & {t - 1, t - 2, t - 3}), d2=(n - n2) if n2 else None))
    ever = {k for k in ND[2020]}
    print(f"  molecules {len({p['k'] for p in P2})}; shortage names matched to them {len(set(all_inj_keys) & set().union(*[set(v) for v in ND.values()]))} of {len(all_inj_keys)}; outcome rate {np.mean([p['y'] for p in P2]):.1%}")
    for b in ["1", "2", "3", "4+"]:
        r_, n_ = rate([p for p in P2 if bucket(p["n"]) == b]); print(f"  {b:>3} makers: {r_:.1%} of {n_}")
    R2 = rr(P2); c2 = boot(P2, B=1000)
    print(f"  RR 1-2 vs 4+: {R2[0]:.2f} ({R2[1]:.1%} vs {R2[2]:.1%}), 95% {c2[0]:.2f} to {c2[1]:.2f}")
    s2 = [p for p in P2 if not p["prior"]]; R2b = rr(s2)
    print(f"  without prior shortage: RR {R2b[0]:.2f} ({R2b[1]:.1%} vs {R2b[2]:.1%})")
    for lab, f in (("lost 1+", lambda d: d <= -1), ("no change", lambda d: d == 0), ("gained 1+", lambda d: d >= 1)):
        r_, n_ = rate([p for p in P2 if p["d2"] is not None and f(p["d2"])]); print(f"  {lab:>9}: {r_:.1%} of {n_}")
    both = [(makers[t][k], ND[t][k]) for t in makers for k in makers[t] if k in ND.get(t, {})]
    print(f"  agreement with crosswalk makers: corr {np.corrcoef(np.array(both).T)[0,1]:.2f}, NDC dir higher in {np.mean([b > a for a, b in both]):.0%}")

    # ---- price per billing unit (descriptive)
    pr = {}
    for y in years:
        q, path = nearest(pfiles, y)
        if path: pr[y] = prices(path)
    print("\nprice files used:", {y: nearest(pfiles, y)[0] for y in years})
    main_code = {}
    for y in makers:
        cnt = collections.Counter(code_mol[y][c] for c in code_mol[y])
    # molecule's main code = the code with most NDCs in the latest crosswalk
    last = max(makers)
    lastrows = crosswalk(nearest(xfiles, last)[1])
    codes_by_mol = collections.defaultdict(collections.Counter)
    for r in lastrows:
        k = code_mol[last].get(r["code"])
        if k: codes_by_mol[k][r["code"]] += 1
    for k, c in codes_by_mol.items(): main_code[k] = c.most_common(1)[0][0]

    def pchg(k, a, b):
        c = main_code.get(k)
        pa, pb = pr.get(a, {}).get(c), pr.get(b, {}).get(c)
        if not pa or not pb or pa["dose"].upper() != pb["dose"].upper() or pa["limit"] <= 0: return None
        return pb["limit"] / pa["limit"] - 1

    print("TEST 7 (descriptive): ASP per unit tercile at t, outcome rate by maker bucket")
    for p in P:
        c = main_code.get(p["k"]); v = pr.get(p["t"], {}).get(c); p["price"] = v["limit"] if v else None
    pv = [p["price"] for p in P if p["price"]]
    t1, t2 = np.percentile(pv, [33.3, 66.7])
    for lab, f in (("cheapest third", lambda v: v <= t1), ("middle", lambda v: t1 < v <= t2), ("dearest third", lambda v: v > t2)):
        s = [p for p in P if p["price"] and f(p["price"])]; R7 = rr(s)
        print(f"  {lab}: RR {R7[0]:.2f} ({R7[1]:.1%} vs {R7[2]:.1%}; n {R7[3]} vs {R7[4]})")

    # ---- the current watch list
    now = max(makers)
    latest = dates[-1]
    cur_short = set(snaps[latest])
    W = []
    for k, n in makers[now].items():
        sy = sorted(short_year.get(k, set()))
        W.append(dict(k=k, n=n, lab=labelers[now][k], n_2021=makers.get(2021, {}).get(k), short_years=sy, short_now=k in cur_short,
                      code=main_code.get(k), p_chg=pchg(k, 2021, now), dose=(pr.get(now, {}).get(main_code.get(k)) or {}).get("dose"),
                      limit=(pr.get(now, {}).get(main_code.get(k)) or {}).get("limit"), anda=len(inj_anda.get(k, ()))))
    vals = np.array([w["n"] for w in W])
    print(f"\nWATCH {now} ({used_q[now]}): {len(W)} molecules; makers p1..p99", np.percentile(vals, [1, 5, 25, 50, 75, 95, 99]).round(1).tolist())
    print("  makers distribution:", dict(sorted(collections.Counter(min(w['n'], 6) for w in W).items())))
    one2 = [w for w in W if w["n"] <= 2]
    print(f"  1-2 makers: {len(one2)}; of those short now {sum(w['short_now'] for w in one2)}, ever short since 2014 {sum(bool(w['short_years']) for w in one2)}")
    print("\n  10 with most labelers per maker (relabeling) and 10 lowest/highest price change:")
    for w in sorted(W, key=lambda w: -w["lab"] / w["n"])[:10]: print(f"    {w['k']:40s} makers {w['n']} labelers {w['lab']}")
    pc = [w for w in W if w["p_chg"] is not None]
    pcv = np.array([w["p_chg"] for w in pc])
    print("  ASP change 2021->now p1..p99:", np.percentile(pcv, [1, 5, 25, 50, 75, 95, 99]).round(2).tolist(), f"n {len(pc)} of {len(W)}")
    for w in sorted(pc, key=lambda w: w["p_chg"])[:10] + sorted(pc, key=lambda w: -w["p_chg"])[:10]:
        print(f"    {w['k']:40s} {w['code']} {w['dose']:>12s} {w['p_chg']:+.0%} makers {w['n']}")
    if "--list" in sys.argv:
        for w in sorted(one2, key=lambda w: (w["n"], -len(w["short_years"]), w["k"])):
            srcs = "; ".join(sorted(detail[now][w["k"]]))
            print(f"    {w['k']:40s} n {w['n']} lab {w['lab']} 2021 {w['n_2021']} short {w['short_years']} now {w['short_now']} "
                  f"price {w['p_chg'] if w['p_chg'] is None else round(w['p_chg'], 2)} | {srcs}")

    # ---- site data: chart rows with molecule-clustered intervals, and the watch list on molecules with a generic sold now
    def rate_ci(rows, B=2000):
        by = collections.defaultdict(list)
        for r in rows: by[r["k"]].append(r["y"])
        ks = list(by); v = []
        for _ in range(B):
            ys = [y for k in rng.choice(ks, len(ks)) for y in by[k]]
            v.append(np.mean(ys))
        return dict(rate=float(np.mean([r["y"] for r in rows])), n=len(rows), lo=float(np.percentile(v, 2.5)), hi=float(np.percentile(v, 97.5)))
    Pg = [p for p in P if p["gen"]]
    chart_rows = [dict(label="— Makers at the start", n=0, rate=0, lo=0, hi=0)]
    for lab, f in (("1 maker", lambda n: n == 1), ("2 makers", lambda n: n == 2), ("3 makers", lambda n: n == 3),
                   ("4 or 5 makers", lambda n: 4 <= n <= 5), ("6 or more", lambda n: n >= 6)):
        chart_rows.append(dict(label=lab, **rate_ci([p for p in Pg if f(p["n"])])))
    chart_rows.append(dict(label="— Change in makers, prior two years", n=0, rate=0, lo=0, hi=0))
    for lab, f in (("Lost one or more", lambda d: d <= -1), ("No change", lambda d: d == 0), ("Gained one or more", lambda d: d >= 1)):
        chart_rows.append(dict(label=lab, **rate_ci([p for p in Pg if p["d2"] is not None and f(p["d2"])])))
    def rr_ci(rows):
        r0 = rr(rows); c = boot(rows, B=2000); return dict(rr=r0[0], lo=float(c[0]), hi=float(c[1]), a=r0[1], b=r0[2], na=r0[3], nb=r0[4])
    def entry(rows, B=2000):
        g = [r for r in rows if r["d2"] is not None]
        def one(rs):
            a = [r["y"] for r in rs if r["d2"] >= 1]; b = [r["y"] for r in rs if r["d2"] < 1]
            return (np.mean(a) / np.mean(b)) if a and b and np.mean(b) > 0 else float("nan")
        by = collections.defaultdict(list)
        for r in g: by[r["k"]].append(r)
        ks = list(by); v = [one([r for k in rng.choice(ks, len(ks)) for r in by[k]]) for _ in range(B)]
        v = [x for x in v if np.isfinite(x)]
        gain = [r for r in g if r["d2"] >= 1]; rest = [r for r in g if r["d2"] < 1]
        return dict(rr=one(g), lo=float(np.percentile(v, 2.5)), hi=float(np.percentile(v, 97.5)), events=int(sum(r["y"] for r in gain)),
                    n=len(gain), molecules=len({r["k"] for r in gain}), a=float(np.mean([r["y"] for r in gain])), b=float(np.mean([r["y"] for r in rest])))
    ent = entry(Pg); ent_est = entry([p for p in Pg if p["gen2"] and not p["prior"]])
    print(f"\nENTRY (generic universe): gained vs not, RR {ent['rr']:.2f} ({ent['lo']:.2f} to {ent['hi']:.2f}), {ent['events']} events in {ent['n']}; "
          f"established and no recent shortage RR {ent_est['rr']:.2f} ({ent_est['lo']:.2f} to {ent_est['hi']:.2f})")
    watch = []
    for w in sorted([w for w in W if w["n"] <= 2 and w["k"] in G[now]], key=lambda w: (not w["short_now"], -len(w["short_years"]), w["n"], w["k"])):
        pc = w["p_chg"]
        watch.append(dict(name=RAWNAME[w["k"]].most_common(1)[0][0] if RAWNAME[w["k"]] else w["k"], makers=w["n"], makers_2021=w["n_2021"], listed=ND[now].get(w["k"]), short_years=w["short_years"],
                          short_now=w["short_now"], recent=w["short_now"] or any(y >= now - 3 for y in w["short_years"]),
                          price_chg=None if pc is None or pc > 3 or pc < -0.9 else round(pc, 3), price_flag=pc is not None and (pc > 3 or pc < -0.9)))
    gen_now = [w for w in W if w["k"] in G[now]]
    res = dict(asof=dict(crosswalk=f"{used_q[now][0]}-{used_q[now][1]:02d}", shortage=str(latest), first_capture=str(first_cap), captures=len(dates)),
               universe=dict(n=len(gen_now), by_makers={b: sum(1 for w in gen_now if bucket(w["n"]) == b) for b in ["1", "2", "3", "4+"]},
                             all_part_b=len(W)),
               test=dict(rows=chart_rows, base=float(np.mean([p["y"] for p in Pg])), n=len(Pg), molecules=len({p["k"] for p in Pg}),
                         rr_registered=rr_ci(P), rr_generic=rr_ci(Pg), entry=ent, entry_established=ent_est,
                         rr_early=rr_ci([p for p in Pg if p["t"] < 2020]), rr_late=rr_ci([p for p in Pg if p["t"] >= 2020])),
               coverage=dict(names=len(all_inj_keys), matched=len(matched)),
               watch=watch)
    if write:
        OUT.parent.mkdir(parents=True, exist_ok=True)
        OUT.write_text(json.dumps(res) + "\n", encoding="utf-8")
    return res


if __name__ == "__main__":
    main()
