"""Commercial rates for implant MS-DRGs against Medicare, and the spread between national carriers at the same hospital.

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
