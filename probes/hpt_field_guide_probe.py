"""Field guide to hospital price files: what a "commercial" DRG rate in these files is, and how to read it.

    HC_DATA_DIR=<data folder> python probes/hpt_field_guide_probe.py [--json site/data/pricefiles.json]

The number: an inpatient MS-DRG 470 (hip and knee replacement without MCC) dollar rate over what traditional Medicare
paid the same hospital for DRG 470 in 2024 claims (where that cell is suppressed, the hospital's Medicare payment level
across its DRGs times the national DRG 470 payment). Files: CommonSpirit and Providence, 2026. Hospitals: hpt_match.

Methods review (first draft) showed a pooled "cleaning ladder" was mostly a shift in system mix, so every figure here
is by system, and by hospital as well as by row. Rates kept: plan name contains "commercial"; not per diem; not a
placeholder ("no services performed during lookback"); methodology not "other" ("Refer to Algorithm").
Payer classes, by payer name: national or Blue carrier; Medicaid, Medicare Advantage, medical-group or prison plan
filed as commercial; rented network; every other regional plan.
Also: placeholder rates against rates in use on the same file; shared figures; the Medicare Advantage check by system;
matching without state; one carrier's products at one hospital.
"""
import os, sys, re, glob, json, pathlib, collections, functools
import duckdb, numpy as np
sys.path.insert(0, str(pathlib.Path(__file__).parent))
from hpt_match import matcher, tok
DATA = pathlib.Path(os.environ.get("HC_DATA_DIR", pathlib.Path.home() / "hc-data"))
f = [x.replace("\\", "/") for x in glob.glob(str(DATA / "raw/hpt/rows/*/*.parquet"))]
con = duckdb.connect(str(DATA / "warehouse.duckdb"), read_only=True)
ccn = matcher(con)
DRGP = (DATA / "raw/drg/drg_2024.parquet").as_posix()
mcr = {c: p for c, p in duckdb.sql(f"""select "Rndrng_Prvdr_CCN", cast("Avg_Tot_Pymt_Amt" as double) from read_parquet('{DRGP}') where "DRG_Cd" = '470'""").fetchall()}
pidx = dict(duckdb.sql(f"""
  with d as (select "Rndrng_Prvdr_CCN" c, "DRG_Cd" g, cast("Tot_Dschrgs" as double) n, cast("Avg_Tot_Pymt_Amt" as double) p from read_parquet('{DRGP}')),
       nat as (select g, sum(n * p) / sum(n) np from d group by 1)
  select c, sum(n * p) / sum(n * np) from d join nat using (g) group by 1 having sum(n) >= 100""").fetchall())
NAT470 = duckdb.sql(f"""select sum(cast("Tot_Dschrgs" as double) * cast("Avg_Tot_Pymt_Amt" as double)) / sum(cast("Tot_Dschrgs" as double))
    from read_parquet('{DRGP}') where "DRG_Cd" = '470'""").fetchall()[0][0]
medicare = lambda c: mcr.get(c) or (pidx[c] * NAT470 if c in pidx else None)
both = [c for c in mcr if c in pidx]
print(f"Medicare fallback check (2024): estimate over actual, {len(both)} hospitals, median {np.median([pidx[c] * NAT470 / mcr[c] for c in both]):.2f}")

PLACEHOLDER = re.compile(r"no services performed|lookback", re.I)
NATIONAL = re.compile(r"united|uhc|optum|umr|aetna|cigna|anthem|wellpoint|bcbs|blue|regence|premera", re.I)
PARTIAL = re.compile(r"alignment|clevercare|central health plan|brand ?new ?day|devoted|l\.?a\.? care|iehp|inland empire|molina|"
                     r"cal ?optima|partnership|kern family|clinicas|prison|dhmg|\bhcla\b|medcore|primecare|brighthealth|kelsey|"
                     r"\bipa\b|medical group|canopy|\bmhn\b", re.I)
RENTED = re.compile(r"first health|coventry|multiplan|phcs|zelis", re.I)
CLASSES = ["national or Blue carrier", "rented network", "other regional plan", "Medicaid, Medicare Advantage, medical-group or prison plan"]
klass = lambda payer, plan: (CLASSES[3] if PARTIAL.search(f"{payer} {plan}") else CLASSES[0] if NATIONAL.search(payer) else
                             CLASSES[1] if RENTED.search(payer) else CLASSES[2])


def load(plan_rx, not_rx):
    return duckdb.sql(f"""select system, location, hospital_name, file, payer, plan, coalesce(methodology, ''), neg_dollar, coalesce(notes, '')
        from read_parquet({f}) where drg = '470' and setting in ('inpatient', 'both') and payer is not null and neg_dollar > 0
          and regexp_matches(plan, '(?i){plan_rx}') and not regexp_matches(plan || ' ' || payer, '(?i){not_rx}')""").fetchall()


def tag(data):
    out = []
    for system, loc, hname, file, payer, plan, meth, dol, notes in data:
        c = ccn(system, loc, hname); m = medicare(c) if c else None
        if not m: continue
        out.append(dict(system=system, c=c, file=file, payer=payer, plan=plan, meth=meth, dol=dol, x=dol / m, est=c not in mcr,
                        placeholder=bool(PLACEHOLDER.search(notes)), diem="diem" in meth.lower(), other=meth.lower() == "other",
                        cls=klass(payer, plan)))
    return out


def stat(sel):
    if not sel: return dict(rows=0)
    x = np.array([r["x"] for r in sel]); h = collections.defaultdict(list)
    for r in sel: h[r["c"]].append(r["x"])
    hm = np.array([np.median(v) for v in h.values()])
    return dict(rows=len(sel), hospitals=len(h), row_median=float(np.median(x)), p25=float(np.percentile(x, 25)), p75=float(np.percentile(x, 75)),
                hospital_median=float(np.median(hm)), est_share=float(np.mean([r["est"] for r in sel])))


rd = lambda d: {k: (round(v, 3) if isinstance(v, float) else v) for k, v in d.items()}
com = tag(load("commer", "medicare|medicaid|medi-cal|workers"))
keep = lambda r: not (r["placeholder"] or r["diem"] or r["other"])
SYS = ("commonspirit", "providence")
grid = {}
print("\ncommercial DRG 470 over Medicare 2024, by system:")
for sn in SYS:
    a = stat([r for r in com if r["system"] == sn]); k = stat([r for r in com if r["system"] == sn and keep(r)])
    print(f"  {sn:13} every row: {a['rows']} rows {a['hospitals']} hosp, row median {a['row_median']:.2f}x hospital median {a['hospital_median']:.2f}x | "
          f"placeholders, per diems, 'other' out: {k['rows']} rows, {k['row_median']:.2f}x / {k['hospital_median']:.2f}x")
    grid[sn] = {"every row": rd(a), "filtered": rd(k)}
    for cl in CLASSES:
        s = stat([r for r in com if r["system"] == sn and keep(r) and r["cls"] == cl]); grid[sn][cl] = rd(s)
        if s["rows"]: print(f"     {cl:60} {s['rows']:4} rows {s['hospitals']:3} hosp  row median {s['row_median']:.2f}x ({s['p25']:.2f}-{s['p75']:.2f})  hospital median {s['hospital_median']:.2f}x")
pool = {"every row": rd(stat(com)), "filtered": rd(stat([r for r in com if keep(r)]))}
for cl in CLASSES: pool[cl] = rd(stat([r for r in com if keep(r) and r["cls"] == cl]))
print(f"  pooled: every row {pool['every row']['row_median']:.2f}x, filtered {pool['filtered']['row_median']:.2f}x, national/Blue {pool[CLASSES[0]]['row_median']:.2f}x "
      f"(hospital median {pool[CLASSES[0]]['hospital_median']:.2f}x, {pool[CLASSES[0]]['hospitals']} hospitals)")
for cl in CLASSES[1:]:
    names = collections.Counter(r["payer"] for r in com if keep(r) and r["cls"] == cl)
    print(f"  {cl}: payers {names.most_common(14)}")

# Placeholders: prevalence, and level against rates in use for the same file and carrier
allc = duckdb.sql(f"""select system, count(*), count(*) filter (where regexp_matches(coalesce(notes, ''), '(?i)no services performed|lookback')),
    count(*) filter (where coalesce(methodology, '') ilike '%diem%') from read_parquet({f})
    where drg is not null and payer is not null and neg_dollar > 0 and regexp_matches(plan, '(?i)commer') group by 1""").fetchall()
tot = sum(r[1] for r in allc); ph = {r[0]: r[2] / r[1] for r in allc}
print(f"\ncommercial DRG dollar rows {tot:,}: placeholder share by system {ph}; per diem {sum(r[3] for r in allc) / tot:.1%}")
fp = collections.defaultdict(lambda: ([], []))
for r in com:
    if not r["diem"]: fp[(r["file"], r["payer"])][r["placeholder"]].append(r["dol"])
pr = [np.median(v[1]) / np.median(v[0]) for v in fp.values() if v[0] and v[1]]
fl = collections.defaultdict(lambda: ([], []))
for r in com:
    if not r["diem"]: fl[r["file"]][r["placeholder"]].append(r["dol"])
pf = [np.median(v[1]) / np.median(v[0]) for v in fl.values() if v[0] and v[1]]
print(f"placeholder over in-use DRG 470 rate: same file and payer {len(pr)} pairs, median {np.median(pr):.2f}x; same file {len(pf)} files, median {np.median(pf):.2f}x")

shared = duckdb.sql(f"""with g as (select file, drg, neg_dollar, regexp_matches(plan, '(?i)commer') com, count(distinct payer) np from read_parquet({f})
      where drg is not null and payer is not null and neg_dollar > 0 group by all)
    select sum(np) filter (where np >= 4) / sum(np), sum(np) filter (where np >= 4 and com) / sum(np) filter (where com) from g""").fetchall()[0]
print(f"payer rates whose figure is listed for 4+ payers (file, DRG, dollar): all plans {shared[0]:.1%}, commercial plans {shared[1]:.1%}")

matag = tag(load("medicare", "medicaid|medi-cal"))
ma_sys = {sn: rd(stat([r for r in matag if r["system"] == sn and not (r["placeholder"] or r["diem"])])) for sn in SYS}
for sn, s_ in ma_sys.items(): print(f"Medicare Advantage DRG 470, {sn}: {s_['rows']} rows at {s_['hospitals']} hospitals, row median {s_['row_median']:.2f}x ({s_['p25']:.2f}-{s_['p75']:.2f})")
csma = collections.defaultdict(set)
for r in matag:
    if r["system"] == "commonspirit" and not (r["placeholder"] or r["diem"]): csma[r["file"]].add(round(r["dol"]))
print(f"  CommonSpirit: distinct Medicare Advantage DRG 470 figures per file, median {np.median([len(v) for v in csma.values()]):.0f} "
      f"(files {len(csma)}; payers per file median {np.median([sum(1 for r in matag if r['file'] == k) for k in csma]):.0f})")

# Matching: files carry no state; name matching against every hospital (a baseline that cannot use state) against the audited matcher
H = [(c, tok(n)) for c, n in con.sql("select ccn, hospital_name from fct_hospital_squeeze where is_current order by ccn").fetchall()]
@functools.lru_cache(maxsize=None)
def naive(loc):
    t = tok(loc); b = max(H, key=lambda h: len(t & h[1]) / max(1, len(t | h[1])))
    return b[0] if len(t & b[1]) / max(1, len(t | b[1])) >= 0.5 else None
locs = duckdb.sql(f"select distinct system, location, hospital_name, file from read_parquet({f}) where location is not null").fetchall()
sysccn = {sn: {c for (c,) in con.sql(f"select ccn from stg_ahrq_hospital where ahrq_system_name = '{n}'").fetchall()}
          for sn, n in (("commonspirit", "CommonSpirit Health"), ("providence", "Providence"))}
nm = [(s, l, naive(l), ccn(s, l, h)) for s, l, h, _ in locs]
matched = [x for x in nm if x[2]]; outside = [x for x in matched if x[2] not in sysccn[x[0]]]
print(f"\nmatching, {len(nm)} locations: name match against all hospitals {len(matched)}, of which {len(outside)} outside the file's system; audited {sum(1 for x in nm if x[3])}")

# One carrier's products at one hospital: rates in use, national and Blue carriers
COMPANY = [("United", r"united|uhc|optum|umr"), ("Aetna", r"aetna"), ("Cigna", r"cigna"), ("Anthem", r"anthem|wellpoint"),
           ("Regence", r"regence"), ("Premera", r"premera"), ("BCBS of Arizona", r"bcbs - az|bcbs az"), ("BCBS of Texas", r"bcbs - tx|bcbs tx")]
co = lambda p, q: next((n for n, rx in COMPANY if re.search(rx, f"{p} {q}", re.I)), None)
prod = collections.defaultdict(dict)
for r in com:
    if keep(r) and co(r["payer"], r["plan"]): prod[(r["file"], co(r["payer"], r["plan"]))][r["plan"]] = r["dol"]
ps = [max(v.values()) / min(v.values()) for v in prod.values() if len(v) >= 2]
print(f"one carrier, several products, same hospital: {len(ps)} pairs; highest over lowest median {np.median(ps):.2f}x, middle half {np.percentile(ps, 25):.2f}-{np.percentile(ps, 75):.2f}")

# National and Blue carriers at CommonSpirit: placeholder rates against rates in use, and hospitals with any national rate
csn = [r for r in com if r["system"] == "commonspirit" and r["cls"] == CLASSES[0] and not r["diem"]]
nat_ph = stat([r for r in csn if r["placeholder"]]); nat_any = len({r["c"] for r in csn})
print(f"CommonSpirit national/Blue: placeholders {nat_ph['rows']} rows, median {nat_ph['row_median']:.2f}x; hospitals with any national rate {nat_any}")
# Commercial rates below 0.7x Medicare that equal, to the cent, a Medicare Advantage figure on the same file (and, as a control, on another file)
mafig = collections.defaultdict(set)
for r in matag: mafig[r["file"]].add(round(r["dol"], 2))
allma = collections.Counter(v for vs in mafig.values() for v in vs)
lowc = [r for r in com if r["system"] == "commonspirit" and keep(r) and r["x"] < 0.7]
same = [r for r in lowc if round(r["dol"], 2) in mafig[r["file"]]]
other = [r for r in lowc if round(r["dol"], 2) not in mafig[r["file"]] and allma[round(r["dol"], 2)] > 0]
print(f"CommonSpirit commercial rates below 0.7x: {len(lowc)}; equal a Medicare Advantage figure on the same file {len(same)}, only on another file {len(other)}; "
      f"payers {collections.Counter(r['payer'] for r in same).most_common(12)}")

if "--json" in sys.argv:
    out = pathlib.Path(sys.argv[sys.argv.index("--json") + 1])
    out.write_text(json.dumps(dict(files=len(f), classes=CLASSES, grid=grid, pool=pool, ma_sys=ma_sys, placeholder_share=ph,
        placeholder_vs_inuse=round(float(np.median(pr)), 2), placeholder_pairs=len(pr), perdiem_share=round(sum(r[3] for r in allc) / tot, 3),
        shared_all=round(shared[0], 3), shared_commercial=round(shared[1], 3), locations=len(nm), naive_matched=len(matched),
        naive_outside=len(outside), product_pairs=len(ps), product_spread=round(float(np.median(ps)), 2),
        product_p75=round(float(np.percentile(ps, 75)), 2), placeholder_same_file=round(float(np.median(pf)), 2), nat_placeholder=rd(nat_ph), nat_any_cs=nat_any,
        low_cs=len(lowc), low_cs_ma=len(same), cs_rows=grid['commonspirit']['every row']['rows'], cs_placeholders=sum(1 for r in com if r['system'] == 'commonspirit' and r['placeholder'])), indent=1))
    print(f"wrote {out}")
