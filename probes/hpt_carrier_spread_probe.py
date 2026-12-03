"""How far apart are national carriers' inpatient prices at the same hospital? (T5, rebuilt after the methods review)

    HC_DATA_DIR=<data folder> python probes/hpt_carrier_spread_probe.py

Rows: commercial dollar rates (case rate or fee schedule, no per diems) for the implant MS-DRGs, from CommonSpirit and
Providence price files. Kept: broad products only (all commercial plans, all other plans, PPO, POS, EPO, open access,
choice); left out: narrow-network and joint-venture products (Anthem Vivity), individual-market, exchange, HMO and
delegated products, placeholder rates the payer never used, and contracts that list separate implant prices.
Carriers are companies (United, Aetna, Cigna, Anthem, Blue Shield of California, Regence, Premera, BCBS of Arizona,
BCBS of Texas), not a pooled "Blue". Hospitals: hpt_match (own-system candidates, audited rejections).
Unit: the hospital. Each carrier's rate over the hospital's own Medicare payment for the DRG (actual cells only), median
across the DRGs it prices there; then highest over lowest carrier where 3+ carriers price at least 3 common DRGs.
Checks: (a) is each carrier's gap stable across DRGs at a hospital (a contract term) or noisy; (b) carrier held fixed
across hospitals; (c) Medicare Advantage mirror on the same rules.
"""
import os, sys, glob, pathlib, re, collections
import duckdb, numpy as np
sys.path.insert(0, str(pathlib.Path(__file__).parent))
from hpt_match import matcher
DATA = pathlib.Path(os.environ.get("HC_DATA_DIR", pathlib.Path.home() / "hc-data"))
f = [x.replace("\\", "/") for x in glob.glob(str(DATA / "raw/hpt/rows/*/*.parquet"))]
con = duckdb.connect(str(DATA / "warehouse.duckdb"), read_only=True)
ccn = matcher(con)
DRGS = ("266", "267", "242", "243", "244", "469", "470", "246", "247", "248", "249", "321", "322", "222", "223", "224", "225", "226", "227",
        "275", "276", "277", "453", "454", "455", "459", "460", "216", "217", "218", "219", "220", "221")
COMPANY = [("United", r"united|uhc|optum|umr"), ("Aetna", r"aetna"), ("Cigna", r"cigna"), ("Anthem", r"anthem"),
           ("Blue Shield of California", r"blue shield ca|blue shield of ca"), ("Regence", r"regence"), ("Premera", r"premera"),
           ("BCBS of Arizona", r"bcbs - az|bcbs az"), ("BCBS of Texas", r"bcbs - tx|bcbs tx|blue cross.*texas")]
company = lambda payer, plan: next((n for n, rx in COMPANY if re.search(rx, f"{payer} {plan}", re.I)), None)
BROAD = re.compile(r"all commercial|all other|all plans|ppo|\bpos\b|\bepo\b|open access|choice", re.I)
NARROW = re.compile(r"vivity|mcs|individual|exchange|marketplace|covered ca|hmo|dhmf|foundation|medical group|\bipa\b|delegat|capitat|"
                    r"narrow|select|tier|navigate|doctors|connect|local|value|signature|savvy|hospice|prison|worker|auto", re.I)
DRGP = (DATA / "raw/drg/drg_2023.parquet").as_posix()
mcr = {(c, d): p for c, d, p in duckdb.sql(f"""select "Rndrng_Prvdr_CCN", "DRG_Cd", cast("Avg_Tot_Pymt_Amt" as double) from read_parquet('{DRGP}')""").fetchall()}
drgin = "(" + ",".join(f"'{d}'" for d in DRGS) + ")"
imp = {r for r in duckdb.sql(f"""select distinct file, payer, plan from read_parquet({f}) where drg is null and payer is not null
        and setting in ('inpatient', 'both') and (neg_dollar > 0 or neg_pct > 0)""").fetchall()}


def cells(plan_rx, exclude_rx):
    """(hospital, DRG, company) -> median dollar rate, under the product and placeholder rules."""
    out = collections.defaultdict(list); n = collections.Counter()
    for system, loc, hname, file, d, payer, plan, meth, dol, notes in duckdb.sql(f"""
        select system, location, hospital_name, file, drg, payer, plan, methodology, neg_dollar, coalesce(notes, '') from read_parquet({f})
        where drg in {drgin} and payer is not null and neg_dollar > 0 and regexp_matches(plan, '(?i){plan_rx}')
          and not regexp_matches(plan, '(?i){exclude_rx}') and coalesce(methodology, '') not ilike '%diem%'""").fetchall():
        co = company(payer, plan)
        if not co: n["not a national carrier"] += 1; continue
        if re.search(r"no services performed|lookback", notes, re.I): n["placeholder"] += 1; continue
        if plan_rx == "commer":
            if NARROW.search(plan) or not BROAD.search(plan): n["narrow or unclear product"] += 1; continue
            if (file, payer, plan) in imp: n["contract lists implant prices"] += 1; continue
        c = ccn(system, loc, hname)
        if not c: n["location not matched"] += 1; continue
        out[(c, d, co)].append(dol); n["kept"] += 1
    return {k: float(np.median(v)) for k, v in out.items()}, n


def by_hospital(cell, label):
    h = collections.defaultdict(lambda: collections.defaultdict(dict))
    for (c, d, co), v in cell.items(): h[c][co][d] = v
    rows = []
    for c, cos in h.items():
        # DRGs priced by every carrier kept at this hospital; carriers with 3+ of them
        cos = {k: v for k, v in cos.items() if len(v) >= 3}
        if len(cos) < 3: continue
        common = set.intersection(*(set(v) for v in cos.values()))
        if len(common) < 3: continue
        rel = {k: [v[d] for d in sorted(common)] for k, v in cos.items()}
        ref = np.exp(np.mean([np.log(x) for x in rel.values()], axis=0))            # geometric mean across carriers, per DRG
        gap = {k: np.log(np.array(x) / ref) for k, x in rel.items()}                 # each carrier's log gap to the average, per DRG
        lvl = {k: float(np.exp(np.median(g))) for k, g in gap.items()}
        within = float(np.median([np.std(g) for g in gap.values()]))                 # how much a carrier's gap moves across DRGs
        m = [rel[k][i] / mcr[(c, d)] for k in rel for i, d in enumerate(sorted(common)) if (c, d) in mcr]
        rows.append(dict(c=c, n=len(cos), drgs=len(common), spread=max(lvl.values()) / min(lvl.values()), lvl=lvl, within=within,
                         low=min(lvl, key=lvl.get), high=max(lvl, key=lvl.get), mcr=float(np.median(m)) if m else None))
    if not rows: print(f"{label}: no hospital has 3+ carriers on 3+ common DRGs"); return rows
    s = np.array([r["spread"] for r in rows])
    print(f"{label}: {len(rows)} hospitals; highest over lowest carrier median {np.median(s):.2f}x, middle half {np.percentile(s, 25):.2f} to "
          f"{np.percentile(s, 75):.2f}, range {s.min():.2f} to {s.max():.2f}; a carrier's gap moves across DRGs by a median SD of {np.median([r['within'] for r in rows]):.3f} (log)")
    return rows


com, n1 = cells("commer", "medicare|medicaid|medi-cal|workers")
print(f"commercial rows: {dict(n1)}")
rows = by_hospital(com, "commercial, broad products")
names = dict(con.sql("select ccn, hospital_name || ', ' || state from fct_hospital_squeeze where is_current").fetchall())
for r in sorted(rows, key=lambda r: r["spread"]):
    print(f"  {r['spread']:.2f}x  {names.get(r['c'], r['c'])[:38]:38} {r['drgs']:2} DRGs  " + ", ".join(f"{k} {v:.2f}" for k, v in sorted(r["lvl"].items(), key=lambda kv: kv[1]))
          + (f"  | carriers' median {r['mcr']:.2f}x Medicare" if r["mcr"] else ""))
print("lowest carrier at each hospital:", dict(collections.Counter(r["low"] for r in rows)), " highest:", dict(collections.Counter(r["high"] for r in rows)))
# carrier held fixed across hospitals: its level relative to the other carriers at the same hospital
fx = collections.defaultdict(list)
for r in rows:
    for k, v in r["lvl"].items(): fx[k].append(v)
print("each carrier relative to the average carrier at the same hospital (median across hospitals; share of hospitals below average):")
for k, v in sorted(fx.items(), key=lambda kv: np.median(kv[1])):
    print(f"  {k:26} {len(v):3} hospitals  median {np.median(v):.2f}x  below average at {np.mean(np.array(v) < 1):.0%}")
mm = [r["mcr"] for r in rows if r["mcr"]]
print(f"national carriers over Medicare (actual Medicare cells only, broad products): median of hospitals {np.median(mm):.2f}x, middle half "
      f"{np.percentile(mm, 25):.2f} to {np.percentile(mm, 75):.2f} ({len(mm)} hospitals)")
ma, n2 = cells("medicare", "medicaid|medi-cal")
by_hospital(ma, "mirror, Medicare Advantage")
