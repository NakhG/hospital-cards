"""D1 probe, group level: payment-group (APC) device-share momentum vs the group's 2025 cost-to-rate gap.
HC_DATA_DIR=<data> python -I probes/device_gap_apc_probe.py"""
import sys, statistics as st, collections
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "export"))
import export_ablation as ea
def spearman(x, y):
    def rk(v):
        o = sorted(range(len(v)), key=lambda i: v[i]); r = [0]*len(v)
        for k, i in enumerate(o): r[i] = k
        return r
    a, b = rk(x), rk(y); ma, mb = st.mean(a), st.mean(b)
    num = sum((p-ma)*(q-mb) for p, q in zip(a, b)); den = (sum((p-ma)**2 for p in a)*sum((q-mb)**2 for q in b))**.5
    return num/den if den else float("nan")

import os
FLOOR = float(os.environ.get("FLOOR", ".30")); DROP = os.environ.get("DROP", "")
O = {y: ea.offsets(y) for y in (2023, 2025, 2027)}
TT = ea.twotimes(); AT = ea.apc_twotimes(); R25 = ea.rates_2025()
rate25 = {v[2]: v[1] for v in R25.values() if v[0] == "J1" and v[2]}
rate27 = collections.defaultdict(float)
for c, d in O[2027].items(): rate27[d["apc"]] = max(rate27[d["apc"]], d["rate"])
grp = collections.defaultdict(list)
for c, d in O[2027].items():
    if c in TT: grp[d["apc"]].append((c, TT[c][1]))
rows = []
for apc, codes in grp.items():
    if apc not in AT or apc not in rate25 or AT[apc][1] < 1000: continue
    def wshare(y):
        pts = [(O[y][c]["pct"], n) for c, n in codes if c in O[y]]
        w = sum(n for _, n in pts)
        return (sum(p*n for p, n in pts)/w, w) if w else (None, 0)
    s27, w27 = wshare(2027); s25, w25 = wshare(2025); s23, w23 = wshare(2023)
    if s27 is None or s27 < FLOOR or s23 is None or w23 < .8*w27: continue
    if apc in DROP.split(","): continue
    top = max(codes, key=lambda t: t[1])
    rows.append(dict(apc=apc, n=AT[apc][1], s23=s23, s25=s25, s27=s27, cover23=w23/w27, cost25=AT[apc][0], rate25=rate25[apc],
                     rate27=rate27[apc], gap25=AT[apc][0]/rate25[apc], top=top[0], topdesc=O[2027][top[0]]["desc"][:34]))
print("groups", len(rows))
g = sorted(r["gap25"] for r in rows); q = lambda p: g[int(p*(len(g)-1))]
print("gap25 p5/25/50/75/95", [round(q(p), 2) for p in (.05, .25, .5, .75, .95)])
m1 = [r["s25"]-r["s23"] for r in rows]; m2 = [r["s27"]-r["s25"] for r in rows]; gp = [r["gap25"] for r in rows]
print("T1 persistence:", round(spearman(m1, m2), 3))
print("T2 backtest (d23-25 vs gap25):", round(spearman(m1, gp), 3), " contemporaneous (d25-27 vs gap25):", round(spearman(m2, gp), 3))
cut = sorted(m1)[int(.8*len(m1))]
print("   top-fifth momentum median gap", round(st.median([r["gap25"] for r, m in zip(rows, m1) if m >= cut]), 3),
      "rest", round(st.median([r["gap25"] for r, m in zip(rows, m1) if m < cut]), 3))
fall = [r["gap25"] for r, m in zip(rows, m1) if m < 0]
print("T3 mirror: falling-share groups n", len(fall), "median gap", round(st.median(fall), 3), "all", round(st.median(gp), 3))
if os.environ.get("QUIET"): raise SystemExit
print("\nAll groups by latest momentum (d25-27):")
for r in sorted(rows, key=lambda r: r["s27"]-r["s25"], reverse=True):
    print(f'APC {r["apc"]} n {r["n"]:>7,} top {r["top"]} {r["topdesc"]:<34} share {r["s23"]:.2f}>{r["s25"]:.2f}>{r["s27"]:.2f} gap25 {r["gap25"]:.2f} rate25 {r["rate25"]:>8,.0f} rate27 {r["rate27"]:>8,.0f} cover23 {r["cover23"]:.2f}')
