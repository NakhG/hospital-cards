"""E3: does a worn equipment fleet flag hospitals that later close or exit Medicare?

    HC_DATA_DIR=<data folder> python -I probes/equipment_exit_probe.py

Rules: THESIS_LOG E3 (written before results). Wear from Worksheet G lines 23/24, cleaning as in equipment_catchup_probe.
"""
import collections
import importlib.util
import pathlib

import duckdb
import numpy as np

HERE = pathlib.Path(__file__).parent
spec = importlib.util.spec_from_file_location("e", HERE / "equipment_catchup_probe.py"); e = importlib.util.module_from_spec(spec); spec.loader.exec_module(e)
EXIT = ("closure_or_merger", "involuntary", "voluntary_withdrawal")
rng = np.random.default_rng(9)


def mh(rows, expo, strat):
    num = den = 0.0
    for s in {strat(r) for r in rows}:
        x = [r for r in rows if strat(r) == s]; n = len(x)
        a = sum(r["ex"] for r in x if expo(r)); n1 = sum(1 for r in x if expo(r))
        c = sum(r["ex"] for r in x if not expo(r)); n0 = n - n1
        if n1 and n0:
            num += a * n0 / n; den += c * n1 / n
    return num / den if den else float("nan")


def main():
    H, chow = e.load()
    w = duckdb.connect(str(e.DATA / "warehouse.duckdb"), read_only=True)
    X = {c: (t, d) for c, t, d in w.execute("select ccn, exit_type, termination_date from dim_hospital_exit").fetchall()}
    for base in (2016, 2018):
        rows = []
        for (c, y), h in H.items():
            if y != base or not e.wear_ok(h, chow) or not h["npr"] or h["npr"] <= 0:
                continue
            t, d = X.get(c, (None, None))
            ex = int(t in EXIT and d is not None and base + 1 <= d.year <= base + 5)
            other = t if (d is not None and base + 1 <= d.year <= base + 5 and t not in EXIT) else None
            rows.append(dict(c=c, w=h["a"] / h["g"], m=(h["oi"] or 0) / h["npr"], band=e.band(h["beds"]), ex=ex, other=other, h=h))
        wc = np.percentile([r["w"] for r in rows], 80); mc = np.percentile([r["m"] for r in rows], [33.3, 66.7])
        for r in rows:
            r["top"] = r["w"] >= wc; r["mt"] = int(np.searchsorted(mc, r["m"]))
        top = [r for r in rows if r["top"]]; rest = [r for r in rows if not r["top"]]
        crude = np.mean([r["ex"] for r in top]) / np.mean([r["ex"] for r in rest])
        strat = lambda r: (r["mt"], r["band"])
        adj = mh(rows, lambda r: r["top"], strat)
        bs = []
        ids = list(range(len(rows)))
        for _ in range(1000):
            s = [rows[i] for i in rng.choice(ids, len(ids))]
            bs.append(mh(s, lambda r: r["top"], strat))
        lo, hi = np.nanpercentile(bs, [2.5, 97.5])
        marg = mh(rows, lambda r: r["mt"] == 0, lambda r: r["band"])
        both = mh(rows, lambda r: r["mt"] == 0, lambda r: (r["band"], r["top"]))
        print(f"\nbase {base}: hospitals {len(rows)}, exits {sum(r['ex'] for r in rows)} (top wear {sum(r['ex'] for r in top)} of {len(top)}, rest {sum(r['ex'] for r in rest)} of {len(rest)})")
        print(f"  exit rate top wear {np.mean([r['ex'] for r in top]):.1%} vs rest {np.mean([r['ex'] for r in rest]):.1%}; crude RR {crude:.2f}")
        print(f"  MH RR adjusted for margin tercile x bed band: {adj:.2f} (95% {lo:.2f} to {hi:.2f})")
        print(f"  benchmark: bottom margin tercile RR (by bed band) {marg:.2f}; after also stratifying on wear {both:.2f}")
        print("  not counted (merger/status change) top vs rest:", collections.Counter(r["other"] for r in top if r["other"]), collections.Counter(r["other"] for r in rest if r["other"]))
        for b in (0, 1, 2):
            t = [r["ex"] for r in top if r["band"] == b]; o = [r["ex"] for r in rest if r["band"] == b]
            print(f"  bed band {b}: top {np.mean(t):.1%} (n {len(t)}) vs rest {np.mean(o):.1%} (n {len(o)})")


if __name__ == "__main__":
    main()
