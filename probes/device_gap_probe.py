"""D1 probe: does device-share momentum in Medicare's outpatient rule flag where rates will lag device cost?
HC_DATA_DIR=<data> python -I probes/device_gap_probe.py"""
import sys, statistics as st
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "export"))
import export_ablation as ea

def spearman(x, y):
    def rk(v):
        o = sorted(range(len(v)), key=lambda i: v[i]); r = [0]*len(v)
        for k, i in enumerate(o): r[i] = k
        return r
    a, b = rk(x), rk(y); n = len(x); ma, mb = st.mean(a), st.mean(b)
    num = sum((p-ma)*(q-mb) for p, q in zip(a, b)); den = (sum((p-ma)**2 for p in a)*sum((q-mb)**2 for q in b))**.5
    return num/den if den else float("nan")

O = {y: ea.offsets(y) for y in (2023, 2024, 2025, 2026, 2027)}
TT = ea.twotimes(); R25 = ea.rates_2025()
rows = []
for c, d27 in O[2027].items():
    if d27["pct"] < .30 or c not in TT or TT[c][1] < 500: continue
    if not all(c in O[y] for y in (2023, 2025)): continue
    cost25, n25 = TT[c]
    r25 = R25.get(c)
    if not r25 or not r25[1]: continue
    rows.append(dict(code=c, desc=d27["desc"][:38], apc=d27["apc"], n=n25,
        s23=O[2023][c]["pct"], s25=O[2025][c]["pct"], s26=O[2026].get(c, {}).get("pct"), s27=d27["pct"],
        dev27=d27["dev"], rate27=d27["rate"], rate25=r25[1], cost25=cost25, gap25=cost25/r25[1],
        apc_moved=(O[2023][c]["apc"] != d27["apc"])))
print("codes", len(rows), "apc moved 2023->2027:", sum(r["apc_moved"] for r in rows))
gaps = sorted(r["gap25"] for r in rows)
q = lambda v, p: v[int(p*(len(v)-1))]
print("gap25 p1/5/25/50/75/95/99", [round(q(gaps, p), 2) for p in (.01, .05, .25, .5, .75, .95, .99)])
m1 = [r["s25"]-r["s23"] for r in rows]; m2 = [r["s27"]-r["s25"] for r in rows]; g = [r["gap25"] for r in rows]
print("T1 persistence spearman(d23-25, d25-27):", round(spearman(m1, m2), 3))
print("T2 backtest spearman(d23-25, gap25):", round(spearman(m1, g), 3))
cut = sorted(m1)[int(.8*len(m1))]
top = [r["gap25"] for r, m in zip(rows, m1) if m >= cut]; rest = [r["gap25"] for r, m in zip(rows, m1) if m < cut]
print("   top-fifth momentum median gap", round(st.median(top), 3), "rest", round(st.median(rest), 3), "n", len(top), len(rest))
fall = [r["gap25"] for r, m in zip(rows, m1) if m < -0.02]
print("T3 mirror: falling-share codes n", len(fall), "median gap", round(st.median(fall), 3) if fall else None, "all median", round(st.median(g), 3))
# Same-window check: share change 2025->2027 (contemporaneous with the 2025 claims) vs gap25
print("   contemporaneous spearman(d25-27, gap25):", round(spearman(m2, g), 3))
stay = [r for r in rows if not r["apc_moved"]]
print("   no-APC-move subset n", len(stay), "T1", round(spearman([r['s25']-r['s23'] for r in stay], [r['s27']-r['s25'] for r in stay]), 3),
      "T2", round(spearman([r['s25']-r['s23'] for r in stay], [r['gap25'] for r in stay]), 3))
ab = next((r for r in rows if r["code"] == "93656"), None)
if ab:
    rk = sorted(m1, reverse=True).index(ab["s25"]-ab["s23"]) + 1
    print("T4 93656: d23-25", round(ab["s25"]-ab["s23"], 3), "rank", rk, "of", len(rows), "gap25", round(ab["gap25"], 3))
print("\nTop 20 by latest momentum d25-27 (share points), with $ volume proxy:")
for r in sorted(rows, key=lambda r: r["s27"]-r["s25"], reverse=True)[:20]:
    print(f'{r["code"]} {r["desc"]:<38} apc {r["apc"]} n {r["n"]:>6} share {r["s23"]:.2f}>{r["s25"]:.2f}>{r["s26"] or 0:.2f}>{r["s27"]:.2f} gap25 {r["gap25"]:.2f} rate27 {r["rate27"]:,.0f} dev27 {r["dev27"]:,.0f}')
print("\nHighest and lowest gap25:")
for r in sorted(rows, key=lambda r: r["gap25"])[-10:] + sorted(rows, key=lambda r: r["gap25"])[:10]:
    print(f'{r["code"]} {r["desc"]:<38} apc {r["apc"]} n {r["n"]:>6} gap25 {r["gap25"]:.2f} cost25 {r["cost25"]:,.0f} rate25 {r["rate25"]:,.0f} moved {r["apc_moved"]}')
