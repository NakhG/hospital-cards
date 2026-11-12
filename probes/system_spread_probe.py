"""Do hospitals in one health system spend alike on supplies and drugs?

    python probes/system_spread_probe.py

Current general acute hospitals with a combined supply and drug benchmark (case-mix
peers, export/benchmark.py). For systems (home office number) with 5+ benchmarked
hospitals, the spread between a system's 25th and 75th percentile hospital, against
300 random regroupings of the same system hospitals into groups of the same sizes.
Also lists two systems' members and the count of hospitals below zero on patient
care and 15%+ above peers, with and without other income.
"""
import sys, json, collections, duckdb, numpy as np
import os, pathlib
REPO = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "export"))
import benchmark as bm
con = duckdb.connect(str(pathlib.Path(os.environ.get("HC_WAREHOUSE", pathlib.Path(os.environ.get("HC_DATA_DIR", pathlib.Path.home() / "hc-data")) / "warehouse.duckdb"))), read_only=True)
B, R, _ = bm.compute(con, types=("STH",))
cur = {r[0]: r for r in con.sql("select ccn, file_year, home_office_number, home_office_name, operating_income, net_patient_revenue, hospital_name, state from fct_hospital_squeeze where is_current").fetchall()}
oth = {r[0]: r[1] for r in con.sql("select f.ccn, f.other_income from fct_hospital_year f join fct_hospital_squeeze q on q.ccn=f.ccn and q.file_year=f.file_year and q.is_current and not f.is_partial_year").fetchall()}
pos = {(c, int(y)): i for i, (c, y) in enumerate(zip(B["ccn"], B["year"]))}
n = len(B["ccn"]); both = np.ones(n, bool); own = np.zeros(n); peer = np.zeros(n); cat = {}
for k in ("supplies", "drugs"):
    c = bm.CATEGORIES[k]; pm = R["cmi"][k]["peer_med"]; g = B["unit_"+k]/pm-1
    ok = B["ok_"+k]&np.isfinite(g)&(g>=bm.EXTREME_LOW)&(g<=bm.EXTREME_HIGH); both &= ok
    own += np.where(ok, B["unit_"+k]*B[c["denom"]], 0); peer += np.where(ok, pm*B[c["denom"]], 0); cat[k] = g
gp = np.where(both, own/np.where(peer>0, peer, np.nan)-1, np.nan)
rows = []
for c, r in cur.items():
    i = pos.get((c, r[1]))
    if i is not None and np.isfinite(gp[i]): rows.append((c, r[2], gp[i], peer[i], cat["supplies"][i], cat["drugs"][i]))
g_all = np.array([x[2] for x in rows]); p_all = np.array([x[3] for x in rows])
groups = collections.defaultdict(list)
for j, x in enumerate(rows):
    if x[1]: groups[x[1]].append(j)
sizes = [len(v) for v in groups.values() if len(v) >= 5]
def stats(idx_groups):
    spreads, tot = [], 0
    for idx in idx_groups:
        g = g_all[idx]; q25, q75 = np.quantile(g, [.25, .75]); spreads.append(q75-q25)
        tot += np.sum(np.maximum(0, g-q25)*p_all[idx])
    return np.median(spreads), tot
real = stats([np.array(v) for v in groups.values() if len(v) >= 5])
rng = np.random.default_rng(0); sims = []
pool_sys = np.array([j for v in groups.values() for j in v])   # hospitals in any system
for _ in range(300):
    perm = rng.permutation(pool_sys); k = 0; gs = []
    for s in sizes: gs.append(perm[k:k+s]); k += s
    sims.append(stats(gs))
sims = np.array(sims)
print(f"real: median spread {real[0]:.3f}, total ${real[1]/1e9:.2f}B over {len(sizes)} systems")
print(f"random same-size groups of system hospitals: median spread {np.median(sims[:,0]):.3f} (5-95%: {np.percentile(sims[:,0],5):.3f}-{np.percentile(sims[:,0],95):.3f}), total ${np.median(sims[:,1])/1e9:.2f}B ({np.percentile(sims[:,1],5)/1e9:.2f}-{np.percentile(sims[:,1],95)/1e9:.2f})")
print("share of random draws with spread <= real:", np.mean(sims[:,0] <= real[0]))
# per-size: big systems vs small
for lo, hi in ((5, 9), (10, 1000)):
    rg = [np.array(v) for v in groups.values() if lo <= len(v) <= hi]
    print(f"systems with {lo}-{hi} benchmarked: n={len(rg)}, median spread {np.median([np.subtract(*np.quantile(g_all[x],[.75,.25])) for x in rg]):.3f}")
for num in ("HF8048", "44H070"):
    print(num, [(cur[rows[j][0]][6][:28], round(rows[j][2],2), round(rows[j][4],2), round(rows[j][5],2)) for j in groups[num]])
# 444 check
neg = []
for c, r in cur.items():
    i = pos.get((c, r[1]))
    if r[4] is not None and r[5] and r[4] < 0 and i is not None and np.isfinite(gp[i]) and gp[i] >= 0.15:
        neg.append((c, (r[4] + (oth.get(c) or 0)) / r[5]))
print("below zero on patient care and 15%+ above peers:", len(neg), "; still below zero after other income:", sum(x[1] < 0 for x in neg))
print("\nBy category: real within-system spread vs random same-size groups of system hospitals")
for ci, name in ((4, "supplies"), (5, "drugs"), (2, "combined")):
    v = np.array([x[ci] for x in rows])
    gl = [np.array(x) for x in groups.values() if len(x) >= 5]
    real_s = np.median([np.subtract(*np.quantile(v[x], [.75, .25])) for x in gl])
    sim = []
    for _ in range(300):
        perm = rng.permutation(pool_sys); k = 0; ss = []
        for s in sizes: ss.append(np.subtract(*np.quantile(v[perm[k:k+s]], [.75, .25]))); k += s
        sim.append(np.median(ss))
    sim = np.array(sim)
    # also: share of variance between systems (ICC-like): variance of system means / total
    means = np.array([v[x].mean() for x in gl]); allv = np.concatenate([v[x] for x in gl])
    print(f"  {name}: real {real_s:.3f}, random {np.median(sim):.3f} (5-95% {np.percentile(sim,5):.3f}-{np.percentile(sim,95):.3f}), share of random <= real {np.mean(sim <= real_s):.3f}; between-system share of variance {means.var()/allv.var():.2f}")
