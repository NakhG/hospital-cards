"""Field guide to hospital price files: how much does each reading choice move one number?

    HC_DATA_DIR=<data folder> python probes/hpt_field_guide_probe.py [--json site/data/pricefiles.json]

The number: a commercial MS-DRG 470 (hip and knee replacement without MCC) inpatient dollar rate over what traditional
Medicare paid the same hospital for DRG 470 (2023 claims; where the cell is suppressed, the hospital's Medicare payment
level times the national DRG 470 payment). Files: CommonSpirit and Providence, 2026. Hospitals: hpt_match (audited).

Ladder, order fixed before running:
  0  every row under a plan name containing "commercial", dollar amount > 0
  1  drop per diems (a daily rate, not a case price)
  2  drop placeholder rates ("no services performed during lookback")
  3  drop one figure shared by 4+ payers for the same DRG on the same file
  4  drop exchange and individual-market products
  5  drop HMO, narrow-network, medical-group and delegated products (broad PPO-type products remain)
Each rung reports rows, hospitals, files, the row median and the median of hospital medians, and each filter's
leave-one-out effect against the fully filtered figure. Mirror: Medicare Advantage rows through rungs 0 to 3.
Off the ladder: matching errors from name matching across all hospitals; a carrier's spread across its own
products at one hospital; how much a carrier's gap to other carriers moves across DRGs.
"""
import os, sys, re, glob, json, pathlib, collections, functools
import duckdb, numpy as np
sys.path.insert(0, str(pathlib.Path(__file__).parent))
from hpt_match import matcher, tok
DATA = pathlib.Path(os.environ.get("HC_DATA_DIR", pathlib.Path.home() / "hc-data"))
f = [x.replace("\\", "/") for x in glob.glob(str(DATA / "raw/hpt/rows/*/*.parquet"))]
con = duckdb.connect(str(DATA / "warehouse.duckdb"), read_only=True)
ccn = matcher(con)
DRGP = (DATA / "raw/drg/drg_2023.parquet").as_posix()
mcr = {c: p for c, p in duckdb.sql(f"""select "Rndrng_Prvdr_CCN", cast("Avg_Tot_Pymt_Amt" as double) from read_parquet('{DRGP}') where "DRG_Cd" = '470'""").fetchall()}
pidx = dict(duckdb.sql(f"""
  with d as (select "Rndrng_Prvdr_CCN" c, "DRG_Cd" g, cast("Tot_Dschrgs" as double) n, cast("Avg_Tot_Pymt_Amt" as double) p from read_parquet('{DRGP}')),
       nat as (select g, sum(n * p) / sum(n) np from d group by 1)
  select c, sum(n * p) / sum(n * np) from d join nat using (g) group by 1 having sum(n) >= 100""").fetchall())
NAT470 = duckdb.sql(f"""select sum(cast("Tot_Dschrgs" as double) * cast("Avg_Tot_Pymt_Amt" as double)) / sum(cast("Tot_Dschrgs" as double))
    from read_parquet('{DRGP}') where "DRG_Cd" = '470'""").fetchall()[0][0]
medicare = lambda c: mcr.get(c) or (pidx[c] * NAT470 if c in pidx else None)

PLACEHOLDER = re.compile(r"no services performed|lookback", re.I)
EXCHANGE = re.compile(r"exchange|marketplace|individual|\bifp\b|covered ca|ambetter|affordable care|on.exchange", re.I)
NARROW = re.compile(r"\bhmo\b|select|tier|navigate|narrow|vivity|local|neighborhood|focus|connect|signature|value|savvy|charter|"
                    r"medical group|\bipa\b|delegat|capitat|kelsey|dhmg|\bhcla\b|primecare|medcore|brighthealth", re.I)
NAMES = ["all rows labelled commercial", "per diems out", "placeholder rates out", "shared figures out", "exchange and individual out",
         "narrow, HMO and medical-group products out"]



def load(plan_rx, not_rx):
    return duckdb.sql(f"""select system, location, hospital_name, file, payer, plan, coalesce(methodology, ''), neg_dollar, coalesce(notes, '')
        from read_parquet({f}) where drg = '470' and setting in ('inpatient', 'both') and payer is not null and neg_dollar > 0
          and regexp_matches(plan, '(?i){plan_rx}') and not regexp_matches(plan || ' ' || payer, '(?i){not_rx}')""").fetchall()


def tag(data):
    """Per row: matched hospital, Medicare figure, and which filters it fails."""
    share = collections.Counter()
    for r in data: share[(r[3], r[7])] += 1                  # payers per (file, dollar figure) for DRG 470
    out = []
    for system, loc, hname, file, payer, plan, meth, dol, notes in data:
        c = ccn(system, loc, hname); m = medicare(c) if c else None
        if not m: continue
        fails = set()
        if "diem" in meth.lower(): fails.add(1)
        if PLACEHOLDER.search(notes): fails.add(2)
        if share[(file, dol)] >= 4: fails.add(3)
        if EXCHANGE.search(f"{payer} {plan}"): fails.add(4)
        if NARROW.search(f"{payer} {plan}"): fails.add(5)
        out.append(dict(system=system, c=c, file=file, payer=payer, plan=plan, x=dol / m, est=c not in mcr, fails=fails))
    return out


def stat(sel):
    if not sel: return dict(rows=0)
    x = np.array([r["x"] for r in sel]); h = collections.defaultdict(list)
    for r in sel: h[r["c"]].append(r["x"])
    hm = np.array([np.median(v) for v in h.values()])
    return dict(rows=len(sel), hospitals=len(h), files=len({r["file"] for r in sel}), row_median=float(np.median(x)),
                p25=float(np.percentile(x, 25)), p75=float(np.percentile(x, 75)), below_07=float(np.mean(x < 0.7)),
                hospital_median=float(np.median(hm)), est_share=float(np.mean([r["est"] for r in sel])))


def ladder(tagged, rungs, label):
    print(f"\n{label}: {len(tagged)} rows matched to a hospital with a Medicare figure")
    out = []
    for k in range(rungs + 1):
        s = stat([r for r in tagged if not (r["fails"] & set(range(1, k + 1)))])
        out.append(dict(step=NAMES[k], **s))
        if s["rows"]:
            print(f"  {k} {NAMES[k]:44} rows {s['rows']:4} hospitals {s['hospitals']:3} files {s['files']:3}  row median {s['row_median']:.2f}x "
                  f"(middle half {s['p25']:.2f}-{s['p75']:.2f}, below 0.7x {s['below_07']:.0%})  hospital median {s['hospital_median']:.2f}x  Medicare estimated {s['est_share']:.0%}")
    full = set(range(1, rungs + 1))
    for k in range(1, rungs + 1):
        s = stat([r for r in tagged if not (r["fails"] & (full - {k}))])
        print(f"  leave-one-out, filter {k} not applied: row median {s['row_median']:.2f}x, hospital median {s['hospital_median']:.2f}x "
              f"(rows {s['rows']}); rows this filter alone removes from the clean set {sum(1 for r in tagged if r['fails'] & full == {k})}")
    return out


com = tag(load("commer", "medicare|medicaid|medi-cal|workers"))
steps = ladder(com, 5, "Commercial DRG 470")
# show what each rung removes: payer and plan strings
for k in range(1, 6):
    gone = collections.Counter((r["payer"], r["plan"]) for r in com if min(r["fails"] or {9}) == k)
    print(f"  first removed at rung {k}: {gone.most_common(8)}")
matag = tag(load("medicare", "medicaid|medi-cal"))
ma = ladder(matag, 3, "Mirror: Medicare Advantage DRG 470")
# by system, placeholders and per diems out: Providence lists full Medicare Advantage DRG rates; CommonSpirit lists a fraction
ma_sys = {sn: stat([r for r in matag if r["system"] == sn and not r["fails"] & {1, 2}]) for sn in ("providence", "commonspirit")}
for sn, s_ in ma_sys.items(): print(f"  {sn}: {s_['rows']} rows at {s_['hospitals']} hospitals, row median {s_['row_median']:.2f}x, middle half {s_['p25']:.2f}-{s_['p75']:.2f}")

# Prevalence across all DRGs, commercial
allc = duckdb.sql(f"""select count(*), count(*) filter (where regexp_matches(coalesce(notes, ''), '(?i)no services performed|lookback')),
    count(*) filter (where coalesce(methodology, '') ilike '%diem%') from read_parquet({f})
    where drg is not null and payer is not null and neg_dollar > 0 and regexp_matches(plan, '(?i)commer')""").fetchall()[0]
by_sys = duckdb.sql(f"""select system, count(*), count(*) filter (where regexp_matches(coalesce(notes, ''), '(?i)no services performed|lookback'))
    from read_parquet({f}) where drg is not null and payer is not null and neg_dollar > 0 and regexp_matches(plan, '(?i)commer') group by 1""").fetchall()
print(f"\nall commercial DRG dollar rows {allc[0]:,}: placeholder {allc[1] / allc[0]:.1%}, per diem {allc[2] / allc[0]:.1%}; by system {by_sys}")
shared = duckdb.sql(f"""with g as (select file, drg, neg_dollar, count(distinct payer) np from read_parquet({f})
      where drg is not null and payer is not null and neg_dollar > 0 group by all)
    select sum(np) filter (where np >= 4) / sum(np), count(*) filter (where np >= 4) from g""").fetchall()[0]
print(f"rows whose (file, DRG, dollar) figure is listed for 4+ payers: {shared[0]:.1%} ({shared[1]:,} figures)")

# Matching: name matching against every current hospital (the pre-audit method) against the audited matcher
H = [(c, tok(n)) for c, n in con.sql("select ccn, hospital_name from fct_hospital_squeeze where is_current").fetchall()]
@functools.lru_cache(maxsize=None)
def naive(loc):
    t = tok(loc); b = max(H, key=lambda h: len(t & h[1]) / max(1, len(t | h[1])))
    return b[0] if len(t & b[1]) / max(1, len(t | b[1])) >= 0.5 else None
locs = duckdb.sql(f"select distinct system, location, hospital_name, file from read_parquet({f}) where location is not null").fetchall()
state = dict(con.sql("select ccn, state from fct_hospital_squeeze where is_current").fetchall())
sysccn = {sysn: {c for (c,) in con.sql(f"select ccn from stg_ahrq_hospital where ahrq_system_name = '{n}'").fetchall()}
          for sysn, n in (("commonspirit", "CommonSpirit Health"), ("providence", "Providence"))}
nm = [(s, l, naive(l), ccn(s, l, h)) for s, l, h, _ in locs]
matched = [x for x in nm if x[2]]
outside = [x for x in matched if x[2] not in sysccn[x[0]]]
disagree = [x for x in matched if x[3] and x[2] != x[3]]
claim = collections.Counter(x[2] for x in matched)
shared_ccn = sum(1 for x in matched if claim[x[2]] > 1)
print(f"\nmatching, {len(nm)} locations: name match across all hospitals matched {len(matched)}; of those, {len(outside)} land on a hospital outside the "
      f"file's own system, {len(disagree)} differ from the audited match, {shared_ccn} share a CCN with another location; audited matcher matches {sum(1 for x in nm if x[3])}")
for x in outside[:8]: print(f"   {x[1][:45]:45} -> {x[2]} ({state.get(x[2])})")

# One carrier, many products: same file, same carrier, DRG 470, ratio of highest to lowest product rate (clean rows, rungs 1-3)
COMPANY = [("United", r"united|uhc|optum|umr"), ("Aetna", r"aetna"), ("Cigna", r"cigna"), ("Anthem", r"anthem|wellpoint"),
           ("Blue Shield of California", r"blue shield ca|blue shield of ca"), ("Regence", r"regence"), ("Premera", r"premera"),
           ("BCBS of Arizona", r"bcbs - az|bcbs az"), ("BCBS of Texas", r"bcbs - tx|bcbs tx|blue cross.*texas")]
co = lambda p, q: next((n for n, rx in COMPANY if re.search(rx, f"{p} {q}", re.I)), None)
prod = collections.defaultdict(dict)
for r in com:
    if r["fails"] & {1, 2, 3}: continue
    k = co(r["payer"], r["plan"])
    if k: prod[(r["file"], k)][r["plan"]] = r["x"]
pr = [max(v.values()) / min(v.values()) for v in prod.values() if len(v) >= 2]
print(f"one carrier, many products: {len(pr)} (file, carrier) pairs with 2+ products for DRG 470; highest over lowest product median "
      f"{np.median(pr):.2f}x, middle half {np.percentile(pr, 25):.2f}-{np.percentile(pr, 75):.2f}, share at 1.3x or more {np.mean(np.array(pr) >= 1.3):.0%}")

# Who is left after the ladder: national and Blue carriers, rented networks, and everyone else
RENTED = re.compile(r"first health|coventry|multiplan|phcs|md save|zelis|three rivers", re.I)
MAONLY = re.compile(r"alignment|clevercare|central health plan|brand ?new ?day|scan|devoted", re.I)
MEDICAID = re.compile(r"l\.?a\.? care|iehp|inland empire|molina|cal ?optima|health plan of san|partnership|kern family|clinicas|prison", re.I)
klass = lambda r: ("national or Blue carrier" if co(r["payer"], r["plan"]) or re.search(r"bcbs|blue", r["payer"], re.I) else
                   "rented network" if RENTED.search(r["payer"]) else
                   "Medicare Advantage, Medi-Cal or prison plan" if MAONLY.search(r["payer"]) or MEDICAID.search(f"{r['payer']} {r['plan']}") else "other regional plan")
clean = [r for r in com if not r["fails"]]
split = {}
for k in ("national or Blue carrier", "rented network", "Medicare Advantage, Medi-Cal or prison plan", "other regional plan"):
    x = [r for r in clean if klass(r) == k]; s_ = stat(x); split[k] = s_
    if x: print(f"  clean rows, {k:46} rows {s_['rows']:4} hospitals {s_['hospitals']:3} row median {s_['row_median']:.2f}x middle half {s_['p25']:.2f}-{s_['p75']:.2f} below 0.7x {s_['below_07']:.0%}")

if "--json" in sys.argv:
    out = pathlib.Path(sys.argv[sys.argv.index("--json") + 1])
    c0, c5 = steps[0], steps[-1]
    out.write_text(json.dumps(dict(
        ladder=[{k: (round(v, 3) if isinstance(v, float) else v) for k, v in s.items()} for s in steps],
        mirror=[{k: (round(v, 3) if isinstance(v, float) else v) for k, v in s.items()} for s in ma],
        placeholder_share=round(allc[1] / allc[0], 3), perdiem_share=round(allc[2] / allc[0], 3), dollar_rows=allc[0],
        shared_share=round(shared[0], 3), locations=len(nm), naive_matched=len(matched), naive_outside_system=len(outside),
        naive_disagree=len(disagree), naive_shared_ccn=shared_ccn, product_pairs=len(pr), product_spread=round(float(np.median(pr)), 2),
        product_spread_13=round(float(np.mean(np.array(pr) >= 1.3)), 2), files=len(f), ma_sys={k: {a: (round(b, 3) if isinstance(b, float) else b) for a, b in v.items()} for k, v in ma_sys.items()}, split={k: {a: (round(b, 3) if isinstance(b, float) else b) for a, b in v.items()} for k, v in split.items()}), indent=1))
    print(f"wrote {out}")
