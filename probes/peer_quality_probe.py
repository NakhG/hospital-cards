"""Is the within-system spread real, or peer-matching error?

    python probes/peer_quality_probe.py

Tests three objections to the k=25 nearest-neighbour peers (export/benchmark.py,
case-mix mode), on current general acute hospitals in the latest year:

  1. Sparse corners. Does a hospital's gap still depend on the structure it was
     matched on (it should not), and are gaps wider or biased where the nearest
     peers are far away (large academic hospitals)?
  2. Service lines. Do transplant hospitals and high-outpatient hospitals carry
     systematically higher drug gaps?
  3. Geography. How much of the gap variance lies between states, against what
     random state labels of the same sizes would give?

Then reruns the within-system spread test (same method as system_test in
export/export_squeeze.py) on hospitals that pass all three: close peers, no
transplant program, not major teaching.
"""
import collections
import json
import os
import pathlib
import sys

import duckdb
import numpy as np

REPO = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "export"))
import benchmark as bm  # noqa: E402

DATA = pathlib.Path(os.environ.get("HC_DATA_DIR", pathlib.Path.home() / "hc-data"))
WAREHOUSE = pathlib.Path(os.environ.get("HC_WAREHOUSE", DATA / "warehouse.duckdb"))
con = duckdb.connect(str(WAREHOUSE), read_only=True)
B, R, _ = bm.compute(con, types=("STH",))
cur = {r[0]: r for r in con.sql("select ccn, file_year, home_office_number, state from fct_hospital_squeeze where is_current").fetchall()}
con.close()
tx = set(json.loads((REPO / "site" / "data" / "transplant" / "by_ccn.json").read_text(encoding="utf-8")))
year = max(r[1] for r in cur.values())
feats = bm.MODES["cmi"]

# gaps per category and combined, as in the export
n = len(B["ccn"])
both = np.ones(n, bool); own = np.zeros(n); peer = np.zeros(n); cg = {}
for k in ("supplies", "drugs"):
    c = bm.CATEGORIES[k]; pm = R["cmi"][k]["peer_med"]; g = B["unit_" + k] / pm - 1
    ok = B["ok_" + k] & np.isfinite(g) & (g >= bm.EXTREME_LOW) & (g <= bm.EXTREME_HIGH); both &= ok
    own += np.where(ok, B["unit_" + k] * B[c["denom"]], 0); peer += np.where(ok, pm * B[c["denom"]], 0); cg[k] = g
comb = np.where(both, own / np.where(peer > 0, peer, np.nan) - 1, np.nan)

# rows: current hospitals with a combined gap
g_year = np.where((B["type"] == "STH") & (B["year"] == year) & ~B["partial"])[0]
X = np.column_stack([B[f][g_year] for f in feats])
have = np.isfinite(X).all(axis=1)
Z = np.full(X.shape, np.nan)
Z[have] = bm.robust_scale(X[have])
zpos = {i: j for j, i in enumerate(g_year)}
idx = [i for i in g_year if both[i] and B["ccn"][i] in cur and have[zpos[i]]]
idx = np.array(idx)
dist = np.array([np.mean(np.linalg.norm(Z[[zpos[p] for p in R["cmi"]["supplies"]["peers"][i]]] - Z[zpos[i]], axis=1)) for i in idx])
lg = {k: np.log1p(v[idx]) for k, v in (("combined", comb), ("supplies", cg["supplies"]), ("drugs", cg["drugs"]))}
F = np.column_stack([B[f][idx] for f in feats])
ccn = B["ccn"][idx]
teach = B["residents_per_bed"][idx] >= 0.25
is_tx = np.array([c in tx for c in ccn])
outp = B["outpatient_share"][idx]
state = np.array([cur[c][3] for c in ccn])
system = np.array([cur[c][2] or "" for c in ccn])
print(f"{year}: {len(idx):,} current general acute hospitals with a combined gap\n")

print("1. Sparse corners")
for k, y in lg.items():
    A = np.column_stack([np.ones(len(y)), F])
    beta, *_ = np.linalg.lstsq(A, y, rcond=None)
    r2 = 1 - ((y - A @ beta) ** 2).sum() / ((y - y.mean()) ** 2).sum()
    print(f"  {k}: share of gap variance still explained by the matching features: {r2:.3f}")
q = np.quantile(dist, [0.2, 0.4, 0.6, 0.8])
band = np.searchsorted(q, dist)
for b in range(5):
    m = band == b
    y = lg["combined"][m]
    print(f"  peer distance quintile {b + 1}: n={m.sum()}, median gap {np.expm1(np.median(y)):+.0%}, middle-half width {np.subtract(*np.quantile(np.expm1(y), [.75, .25])):.2f}, major teaching {teach[m].mean():.0%}, transplant {is_tx[m].mean():.0%}")
for name, m in (("major teaching (0.25+ residents per bed)", teach), ("other", ~teach)):
    y = np.expm1(lg["combined"][m])
    print(f"  {name}: n={m.sum()}, median gap {np.median(y):+.0%}, middle-half width {np.subtract(*np.quantile(y, [.75, .25])):.2f}")

print("\n2. Service lines")
for k in ("supplies", "drugs"):
    y = np.expm1(lg[k])
    print(f"  {k}: transplant hospitals median {np.median(y[is_tx]):+.0%} (n={is_tx.sum()}), others {np.median(y[~is_tx]):+.0%}")
    hi = outp >= np.quantile(outp, 0.8)
    print(f"  {k}: top fifth by outpatient share median {np.median(y[hi]):+.0%}, others {np.median(y[~hi]):+.0%}")

print("\n3. Geography: share of gap variance between states")
rng = np.random.default_rng(0)
def between(y, lab):
    groups = collections.defaultdict(list)
    for v, l in zip(y, lab):
        groups[l].append(v)
    mu = y.mean()
    return sum(len(v) * (np.mean(v) - mu) ** 2 for v in groups.values()) / ((y - mu) ** 2).sum()
for k in ("supplies", "drugs", "combined"):
    y = lg[k]
    real = between(y, state)
    sims = [between(y, rng.permutation(state)) for _ in range(300)]
    print(f"  {k}: {real:.3f} between states, against {np.median(sims):.3f} for random state labels (95th pct {np.percentile(sims, 95):.3f})")

print("\n4. Within-system spread, all against well-matched hospitals only")
def system_test(mask, draws=300):
    groups = collections.defaultdict(list)
    for j in np.where(mask & (system != ""))[0]:
        groups[system[j]].append(j)
    gl = [np.array(v) for v in groups.values() if len(v) >= 5]
    sizes = [len(v) for v in gl]
    out = {"systems": len(gl), "hospitals": int(sum(sizes))}
    for k in ("combined", "supplies", "drugs"):
        y = np.expm1(lg[k])
        sp = lambda v: np.subtract(*np.quantile(v, [.75, .25]))
        real = np.median([sp(y[v]) for v in gl])
        pool = np.concatenate(gl)
        sims = []
        for _ in range(draws):
            p = rng.permutation(pool); i = 0; ss = []
            for s in sizes:
                ss.append(sp(y[p[i:i + s]])); i += s
            sims.append(np.median(ss))
        sims = np.array(sims)
        out[k] = (round(float(real), 3), round(float(np.median(sims)), 3), round(float(np.mean(sims <= real)), 3))
    return out
close = dist <= np.quantile(dist, 0.8)
print("  all:          ", system_test(np.ones(len(idx), bool)))
print("  well matched: ", system_test(close & ~is_tx & ~teach))
print("  (each category: real spread, random spread, share of random draws as tight)")
