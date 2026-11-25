"""Does the within-system spread hold with AHRQ's system definitions, and does it
differ by ownership?

    python probes/ahrq_system_probe.py

Uses the combined supply and drug gap against peers written by
export/export_squeeze.py (site/data/squeeze/hospitals.json) and AHRQ's 2023
hospital linkage (stg_ahrq_hospital). For systems with 5+ benchmarked hospitals:
median spread between a system's 25th and 75th percentile hospital, against 300
random regroupings into groups of the same sizes, drawn from the same pool
(all system hospitals, or hospitals of the same ownership type).
"""
import collections
import json
import os
import pathlib

import duckdb
import numpy as np

REPO = pathlib.Path(__file__).resolve().parent.parent
DATA = pathlib.Path(os.environ.get("HC_DATA_DIR", pathlib.Path.home() / "hc-data"))
con = duckdb.connect(str(DATA / "warehouse.duckdb"), read_only=True)
ahrq = {c: (s, o) for c, s, o in con.sql(
    "select ccn, ahrq_system_id, ahrq_system_ownership from stg_ahrq_hospital where ahrq_system_id is not null").fetchall()}
t = json.loads((REPO / "site" / "data" / "squeeze" / "hospitals.json").read_text(encoding="utf-8"))
rows = [dict(zip(t["columns"], r)) for r in t["rows"]]
rows = [r for r in rows if r["gap_pct"] is not None]


def spread(v):
    return float(np.subtract(*np.quantile(v, [0.75, 0.25])))


def test(groups, draws=300, seed=0):
    groups = [g for g in groups if len(g) >= 5]
    if len(groups) < 5:
        return None
    sizes = [len(g) for g in groups]
    real = float(np.median([spread(np.array(g)) for g in groups]))
    pool = np.concatenate([np.array(g) for g in groups])
    rng = np.random.default_rng(seed)
    sims = []
    for _ in range(draws):
        p = rng.permutation(pool)
        k, ss = 0, []
        for s in sizes:
            ss.append(spread(p[k:k + s]))
            k += s
        sims.append(np.median(ss))
    sims = np.array(sims)
    return {"systems": len(groups), "hospitals": int(sum(sizes)), "real": round(real, 3),
            "random": round(float(np.median(sims)), 3), "share_random_as_tight": round(float(np.mean(sims <= real)), 3)}


by_sys = collections.defaultdict(list)
own = {}
for r in rows:
    a = ahrq.get(r["ccn"])
    if a:
        by_sys[a[0]].append(r["gap_pct"])
        own[a[0]] = a[1]
print("AHRQ systems, all ownership:", test(list(by_sys.values())))
for o in ("Nonprofit", "Catholic nonprofit", "Public", "Investor-owned"):
    print(f"  {o}:", test([g for s, g in by_sys.items() if own.get(s) == o]))
# level, not just spread: median gap by ownership of the hospital's system
lv = collections.defaultdict(list)
for r in rows:
    a = ahrq.get(r["ccn"])
    lv[a[1] if a else "No AHRQ system"].append(r["gap_pct"])
print("median combined gap against peers by system ownership:",
      {k: (len(v), round(float(np.median(v)), 3)) for k, v in sorted(lv.items(), key=lambda x: str(x[0]))})
