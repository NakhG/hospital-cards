"""SUPERSEDED for the carrier spread by hpt_carrier_spread_probe.py: hospital matching here predates the audit in hpt_match.py.
Commercial rates for implant MS-DRGs against Medicare, and the spread between national carriers at the same hospital.

    HC_DATA_DIR=<data folder> python probes/hpt_drg_rates_probe.py

Commercial: plan names containing "commer" (not Medicare, Medicaid or workers' compensation), dollar case rates or
fee-schedule rates, per diems excluded. Set aside first (DATA_QUIRKS.md): placeholder rates the payer never used
("no services performed during ... lookback"), one dollar figure shared by four or more payers at a file, niche plans.
Payers split into national carriers and the rest (regional plans, Medi-Cal managed care, California medical groups).
Medicare: the hospital's average total Medicare payment for the DRG (2023); where suppressed, the hospital's Medicare
payment level across its DRGs times the national payment for the DRG (median 0.97x the actual where both exist).
Spread: at each hospital and DRG family, each parent carrier's median rate; highest over lowest where 3+ carriers.
Mirror: the same spread among Medicare Advantage carriers, whose rates track Medicare by design.
"""
import os, glob, pathlib, re, collections
import functools
import duckdb, numpy as np
DATA = pathlib.Path(os.environ.get("HC_DATA_DIR", pathlib.Path.home() / "hc-data"))
f = [x.replace("\\", "/") for x in glob.glob(str(DATA / "raw/hpt/rows/*/*.parquet"))]
con = duckdb.connect(str(DATA / "warehouse.duckdb"), read_only=True)
STOP = {"HOSPITAL", "MEDICAL", "CENTER", "CTR", "MED", "THE", "OF", "AND", "HEALTH", "REGIONAL", "COMMUNITY", "INC", "LLC", "ST", "SAINT", "MEMORIAL"}
tok = lambda s: {w for w in re.sub(r"[^A-Z0-9 ]", " ", re.sub(r"['’]", "", (s or "").upper())).split() if w not in STOP and len(w) > 2}
H = [(c, tok(n)) for c, n in con.sql("select ccn, hospital_name from fct_hospital_squeeze where is_current").fetchall()]
@functools.lru_cache(maxsize=None)
def ccn(loc):
    t = tok(loc); b = max(H, key=lambda h: len(t & h[1]) / max(1, len(t | h[1])))
    return b[0] if len(t & b[1]) / max(1, len(t | b[1])) >= 0.5 else None
NATIONAL = re.compile(r"united|uhc|optum|umr|aetna|cigna|bcbs|blue|anthem|regence|premera|medica\b|multiplan|humana|first health|phcs|employer health", re.I)
PARENT = [("United", r"united|uhc|optum|umr"), ("Aetna", r"aetna"), ("Cigna", r"cigna"), ("First Health network", r"first health|coventry"),
          ("Blue plan", r"bcbs|blue|anthem|regence|premera"), ("Humana", r"humana")]
par = lambda p: next((n for n, rx in PARENT if re.search(rx, p or "", re.I)), None)
ODD = re.compile(r"hospice|prison|correction|jail|worker|auto|liability|travel|student|international", re.I)
FAM = {"TAVR": ("266", "267"), "pacemaker": ("242", "243", "244"), "hip/knee": ("469", "470"), "stent": ("246", "247", "248", "249", "321", "322"),
       "ICD": ("222", "223", "224", "225", "226", "227", "275", "276", "277"), "spinal fusion": ("453", "454", "455", "459", "460"),
       "valve, open": ("216", "217", "218", "219", "220", "221")}
FAMOF = {d: k for k, v in FAM.items() for d in v}
DRGS = "(" + ",".join(f"'{d}'" for d in FAMOF) + ")"
DRGP = (DATA / "raw/drg/drg_2023.parquet").as_posix()
mcr = {(c, d): p for c, d, p in duckdb.sql(f"""select "Rndrng_Prvdr_CCN", "DRG_Cd", cast("Avg_Tot_Pymt_Amt" as double) from read_parquet('{DRGP}')""").fetchall()}
pidx = dict(duckdb.sql(f"""
  with d as (select "Rndrng_Prvdr_CCN" c, "DRG_Cd" g, cast("Tot_Dschrgs" as double) n, cast("Avg_Tot_Pymt_Amt" as double) p from read_parquet('{DRGP}')),
       nat as (select g, sum(n * p) / sum(n) np from d group by 1)
  select c, sum(n * p) / sum(n * np) from d join nat using (g) group by 1 having sum(n) >= 100""").fetchall())
nat = dict(duckdb.sql(f"""select "DRG_Cd", sum(cast("Tot_Dschrgs" as double) * cast("Avg_Tot_Pymt_Amt" as double)) / sum(cast("Tot_Dschrgs" as double))
    from read_parquet('{DRGP}') group by 1""").fetchall())
medicare = lambda c, d: mcr.get((c, d)) or (pidx[c] * nat[d] if c in pidx and d in nat else None)

def load(plan_rx, extra=""):
    return duckdb.sql(f"""
      with r as (select location, file, drg, payer, plan, methodology, neg_dollar, coalesce(notes, '') notes from read_parquet({f})
                 where drg in {DRGS} and payer is not null and neg_dollar > 0 and regexp_matches(plan, '(?i){plan_rx}') {extra}
                   and coalesce(methodology, '') not ilike '%diem%'),
           s as (select file, drg, neg_dollar, count(distinct payer) np from r group by 1, 2, 3)
      select r.*, s.np from r join s using (file, drg, neg_dollar)""").fetchall()

def spread(rows, label, keep):
    """Highest over lowest parent-carrier median at the same hospital and DRG, where 3+ carriers price it."""
    hp = collections.defaultdict(lambda: collections.defaultdict(list))
    for loc, file, d, payer, plan, meth, dol, notes, np_ in rows:
        if not keep(payer, plan, notes, np_): continue
        c = ccn(loc); pp = par(payer)
        if c and pp and pp != "First Health network": hp[(c, d)][pp].append(dol)
    out = collections.defaultdict(list)
    for (c, d), m in hp.items():
        m = {k: float(np.median(v)) for k, v in m.items()}
        if len(m) >= 3: out[FAMOF[d]].append((max(m.values()) / min(m.values()), max(m.values()) - min(m.values()), c, d, m))
    for fam, v in sorted(out.items(), key=lambda kv: -len(kv[1])):
        x = np.array([z[0] for z in v]); g = np.array([z[1] for z in v])
        low = collections.Counter(min(z[4], key=z[4].get) for z in v).most_common(2)
        print(f"  {label:18} {fam:14} {len(v):4} hospital-DRGs at {len({z[2] for z in v}):3} hospitals: highest over lowest median {np.median(x):.2f}x "
              f"(middle half {np.percentile(x, 25):.2f} to {np.percentile(x, 75):.2f}), gap median ${np.median(g):,.0f}; lowest most often {low}")
    return out

ok = lambda payer, plan, notes, np_: not re.search(r"no services performed|lookback", notes, re.I) and np_ < 4 and not ODD.search(f"{payer} {plan}")
com = load("commer", "and not regexp_matches(plan, '(?i)medicare|medicaid|medi-cal|workers')")
ma = load("medicare")
aside = collections.Counter(); ratio = collections.defaultdict(list)
for loc, file, d, payer, plan, meth, dol, notes, np_ in com:
    if re.search(r"no services performed|lookback", notes, re.I): aside["placeholder"] += 1; continue
    if ODD.search(f"{payer} {plan}"): aside["niche plan"] += 1; continue
    if np_ >= 4: aside["shared figure"] += 1; continue
    c = ccn(loc); m = medicare(c, d) if c else None
    if not m: aside["no hospital or Medicare match"] += 1; continue
    ratio[(FAMOF[d], "national" if NATIONAL.search(payer) else "regional/Medi-Cal/group")].append((c, dol / m))
print(f"commercial dollar rates on implant DRGs: {len(com):,}; set aside {dict(aside)}")
for fam in FAM:
    for cl in ("national", "regional/Medi-Cal/group"):
        v = ratio.get((fam, cl), [])
        if len(v) < 5: continue
        x = np.array([z[1] for z in v])
        print(f"{fam:14} {cl:24} {len(x):5} rates at {len({z[0] for z in v}):3} hospitals: median {np.median(x):.2f}x Medicare, "
              f"middle half {np.percentile(x, 25):.2f} to {np.percentile(x, 75):.2f}, below 0.7x {np.mean(x < 0.7):.0%}")
print("spread between national carriers at the same hospital and DRG:")
# Shared figures stay in for the spread: national carriers that share one rate are a genuine 1.0x, and dropping them would inflate it.
ok2 = lambda payer, plan, notes, np_: not re.search(r"no services performed|lookback", notes, re.I) and not ODD.search(f"{payer} {plan}")
cs = spread(com, "commercial", ok2)
spread(ma, "Medicare Advantage", ok2)

# --- Carrier held fixed (practitioner review). Blue plans split into the companies they are.
COMPANY = [("United", r"united|uhc|optum|umr"), ("Aetna", r"aetna"), ("Cigna", r"cigna"), ("Anthem", r"anthem|wellpoint"),
           ("Blue Shield of California", r"blue shield ca|blue shield of ca"), ("Regence", r"regence"), ("Premera", r"premera"),
           ("BCBS Arizona", r"bcbs - az|bcbs az|arizona"), ("BCBS Texas", r"bcbs - tx|bcbs tx|texas"), ("Other Blue", r"bcbs|blue")]
company = lambda p: next((n for n, rx in COMPANY if re.search(rx, p or "", re.I)), None)
cell = collections.defaultdict(list)                      # (hospital, DRG, company) -> rate over Medicare
for loc, file, d, payer, plan, meth, dol, notes, np_ in com:
    if not ok2(payer, plan, notes, np_): continue
    c = ccn(loc); co = company(payer); m = medicare(c, d) if c else None
    if c and co and m: cell[(c, d, co)].append(dol / m)
cell = {k: float(np.median(v)) for k, v in cell.items()}
print("each company's rate over Medicare, median across the hospital-DRGs it prices (national carriers):")
for co in [n for n, _ in COMPANY]:
    v = [x for (c, d, k), x in cell.items() if k == co]
    if len(v) >= 20: print(f"  {co:26} {len(v):4} hospital-DRGs at {len({c for (c, d, k) in cell if k == co}):3} hospitals: median {np.median(v):.2f}x, middle half {np.percentile(v, 25):.2f} to {np.percentile(v, 75):.2f}")
# Two-way decomposition of log(rate / Medicare): hospital-DRG effect + company effect + residual
keys = list(cell); y = np.log([cell[k] for k in keys]); hd = [(k[0], k[1]) for k in keys]; co = [k[2] for k in keys]
a = collections.defaultdict(float); b = collections.defaultdict(float)
for _ in range(50):
    s = collections.defaultdict(list)
    for yi, h, c in zip(y, hd, co): s[h].append(yi - b[c])
    a = {h: np.mean(v) for h, v in s.items()}
    s = collections.defaultdict(list)
    for yi, h, c in zip(y, hd, co): s[c].append(yi - a[h])
    b = {c: np.mean(v) for c, v in s.items()}
res_ = np.array([yi - a[h] - b[c] for yi, h, c in zip(y, hd, co)])
multi = [i for i, h in enumerate(hd) if sum(1 for x in hd if x == h) >= 2]
yv = y[multi]; tot = np.var(yv)
print(f"log rate over Medicare, {len(multi)} carrier prices at hospital-DRGs with 2+ carriers: variance explained by hospital-DRG "
      f"{np.var([a[hd[i]] for i in multi]) / tot:.0%}, by company {np.var([b[co[i]] for i in multi]) / tot:.0%}, left over {np.var(res_[multi]) / tot:.0%}")
print("  company effects (relative to the average carrier at the same hospital and DRG): " + ", ".join(f"{c} {np.exp(v - np.mean(list(b.values()))):.2f}x" for c, v in sorted(b.items(), key=lambda kv: kv[1])))

# --- Carve-out check for every family: share of carrier contracts with a DRG rate that also list inpatient implant item prices
imp = {r for r in duckdb.sql(f"""select distinct file, payer, plan from read_parquet({f}) where drg is null and payer is not null and setting in ('inpatient', 'both')
        and (neg_dollar > 0 or neg_pct > 0) and regexp_matches(plan, '(?i)commer')""").fetchall()}
print("share of contracts with a DRG rate that also list separate implant prices (carve-out signal), by family and company:")
for fam in FAM:
    sh = collections.defaultdict(lambda: [0, 0])
    for loc, file, d, payer, plan, meth, dol, notes, np_ in com:
        if FAMOF[d] != fam or not ok2(payer, plan, notes, np_): continue
        co_ = company(payer)
        if co_: sh[co_][0] += (file, payer, plan) in imp; sh[co_][1] += 1
    print(f"  {fam:14} " + ", ".join(f"{k} {v[0] / v[1]:.0%} of {v[1]}" for k, v in sorted(sh.items(), key=lambda kv: -kv[1][1]) if v[1] >= 10))

# --- Strict spread: no carve-out signal on the contract, no delegated, HMO-only or medical-group products
DELEG = re.compile(r"hmo|dhmf|foundation|medical group|\bipa\b|delegat|capitat|exchange|covered ca|marketplace|individual", re.I)
strict = lambda payer, plan, notes, np_, file=None: ok2(payer, plan, notes, np_) and not DELEG.search(plan or "")
rows_s = [r for r in com if (r[1], r[3], r[4]) not in imp and strict(r[3], r[4], r[7], r[8])]
print(f"strict spread ({len(rows_s):,} of {len(com):,} commercial rows: no implant prices on the contract, no delegated, HMO or exchange products):")
st = spread(rows_s, "commercial strict", ok2)
allx = [z[0] for v in st.values() for z in v]
if allx: print(f"  all families together: {len(allx)} hospital-DRGs at {len({z[2] for v in st.values() for z in v})} hospitals, median {np.median(allx):.2f}x, "
              f"middle half {np.percentile(allx, 25):.2f} to {np.percentile(allx, 75):.2f}")
