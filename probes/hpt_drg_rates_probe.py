"""Commercial case rates for implant MS-DRGs against what Medicare pays the same hospital, from price files.

    HC_DATA_DIR=<data folder> python probes/hpt_drg_rates_probe.py

Commercial: plan_name beginning "Commercial", dollar rates, methodology a case rate. Medicare: the hospital's
average total Medicare payment for the DRG (Medicare inpatient by DRG file, 2023). Locations matched to
hospitals by name, as in probes/hpt_implant_probe.py.
"""
import os, glob, pathlib, re
import functools
import duckdb, numpy as np
DATA = pathlib.Path(os.environ.get("HC_DATA_DIR", pathlib.Path.home() / "hc-data"))
f = [x.replace("\\", "/") for x in glob.glob(str(DATA / "raw/hpt/rows/*/*.parquet"))]
con = duckdb.connect(str(DATA / "warehouse.duckdb"), read_only=True)
STOP = {"HOSPITAL", "MEDICAL", "CENTER", "CTR", "MED", "THE", "OF", "AND", "HEALTH", "REGIONAL", "COMMUNITY", "INC", "LLC", "ST", "SAINT", "MEMORIAL"}
tok = lambda s: {w for w in re.sub(r"[^A-Z0-9 ]", " ", (s or "").upper()).split() if w not in STOP and len(w) > 2}
H = [(c, tok(n)) for c, n in con.sql("select ccn, hospital_name from fct_hospital_squeeze where is_current").fetchall()]
@functools.lru_cache(maxsize=None)
def ccn(loc):
    t = tok(loc); b = max(H, key=lambda h: len(t & h[1]) / max(1, len(t | h[1])))
    return b[0] if len(t & b[1]) / max(1, len(t | b[1])) >= 0.5 else None
rates = duckdb.sql(f"""select system, location, drg, median(neg_dollar), count(*) from read_parquet({f})
    where drg is not null and payer is not null and neg_dollar > 1000 and plan ilike 'commercial%' and methodology ilike '%case rate%'
    group by 1, 2, 3""").fetchall()
mcr = {(c, d): p for c, d, p in duckdb.sql(f"""select "Rndrng_Prvdr_CCN", "DRG_Cd", cast("Avg_Tot_Pymt_Amt" as double)
    from read_parquet('{(DATA / "raw/drg/drg_2023.parquet").as_posix()}')""").fetchall()}
out = {}
for sysn, loc, d, r, n in rates:
    c = ccn(loc)
    if c and (c, d) in mcr: out.setdefault(d, []).append((sysn, loc, r, mcr[(c, d)], r / mcr[(c, d)]))
for d, v in sorted(out.items(), key=lambda kv: -len(kv[1])):
    if len(v) < 8: continue
    x = np.array([z[4] for z in v])
    print(f"DRG {d}: {len(v)} hospitals; commercial median ${np.median([z[2] for z in v]):,.0f}, Medicare median ${np.median([z[3] for z in v]):,.0f}; "
          f"commercial over Medicare: median {np.median(x):.2f}x, 25th {np.percentile(x, 25):.2f}, 75th {np.percentile(x, 75):.2f}, max {x.max():.2f}")
    for s in sorted({z[0] for z in v}):
        xs = [z[4] for z in v if z[0] == s]
        if len(xs) >= 4: print(f"   {s}: {len(xs)} hospitals, median {np.median(xs):.2f}x, range {min(xs):.2f} to {max(xs):.2f}")
