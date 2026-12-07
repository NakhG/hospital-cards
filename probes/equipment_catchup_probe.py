"""E2: do hospitals with worn-out movable equipment catch up, or stay worn?

    HC_DATA_DIR=<data folder> python -I probes/equipment_catchup_probe.py

Wear = accumulated depreciation / gross major movable equipment (Worksheet G lines 24 and 23). Purchases = Worksheet A-7
Part I line 6 col 2. Rules: THESIS_LOG E2 (written before results).
"""
import collections
import os
import pathlib

import duckdb
import numpy as np

DATA = pathlib.Path(os.environ.get("HC_DATA_DIR", pathlib.Path.home() / "hc-data"))
rng = np.random.default_rng(5)


def load():
    w = duckdb.connect(str(DATA / "warehouse.duckdb"), read_only=True)
    R = w.execute("""select ccn, file_year, movable_equip_balance_sheet, abs(movable_equip_accum_depreciation), movable_equip_purchases,
        movable_equip_acquisitions, movable_equip_begin, movable_equip_end, operating_expense, operating_income, net_patient_revenue,
        beds, home_office_number, control_type_code, hospital_name, state
        from fct_hospital_year where substr(ccn,3,2) between '00' and '08' and not is_partial_year""").fetchall()
    cols = ["ccn", "y", "g", "a", "p", "acq", "b", "e", "opex", "oi", "npr", "beds", "ho", "ctrl", "name", "st"]
    H = {(r[0], r[1]): dict(zip(cols, r)) for r in R}
    chow = collections.defaultdict(set)
    for s, b, d in w.execute("select seller_ccn, buyer_ccn, effective_date from stg_hospital_chow where effective_date is not null").fetchall():
        for c in (s, b):
            if c:
                chow[c].add(d.year)
    return H, chow


def clean_purchase(h):
    if h["p"] is None or h["p"] < 0:
        return False
    if h["acq"] is not None and h["p"] > 1.01 * h["acq"] + 1:
        return False
    if h["b"] and h["p"] > 3 * h["b"]:
        return False
    if h["b"] is not None and h["e"] and h["b"] < 0.1 * h["e"]:
        return False
    return True


def wear_ok(h, chow):
    return (h["g"] and h["g"] > 1e5 and h["a"] is not None and 0 < h["a"] <= 1.2 * h["g"]
            and not any(abs(h["y"] - z) <= 1 for z in chow[h["ccn"]]))


def band(beds):
    return 0 if not beds else (0 if beds < 100 else 1 if beds < 300 else 2)


def boot(vals_top, vals_mid, ids_top, ids_mid, n=1000):
    """hospital-cluster bootstrap of the ratio of medians top/mid - 1"""
    bt, bm = collections.defaultdict(list), collections.defaultdict(list)
    for v, i in zip(vals_top, ids_top): bt[i].append(v)
    for v, i in zip(vals_mid, ids_mid): bm[i].append(v)
    kt, km = list(bt), list(bm); out = []
    for _ in range(n):
        st = np.concatenate([bt[k] for k in rng.choice(kt, len(kt))]); sm = np.concatenate([bm[k] for k in rng.choice(km, len(km))])
        out.append(np.median(st) / np.median(sm) - 1)
    return np.percentile(out, [2.5, 97.5])


def main():
    H, chow = load()
    rows = []  # (ccn, base year, wear, outcome A, quintile filled later)
    for (c, y), h in H.items():
        if not (2014 <= y <= 2019) or not wear_ok(h, chow) or not h["opex"] or h["opex"] <= 0:
            continue
        fut = [H.get((c, y + k)) for k in (1, 2, 3)]
        if any(f is None or not clean_purchase(f) or any(abs(f["y"] - z) <= 1 for z in chow[c]) for f in fut):
            continue
        rows.append(dict(c=c, y=y, w=h["a"] / h["g"], A=sum(f["p"] for f in fut) / h["opex"], band=band(h["beds"]),
                         sys=bool(h["ho"]), ctrl=h["ctrl"], m=(h["oi"] or 0) / h["npr"] if h["npr"] else None))
    for y in range(2014, 2020):
        ys = [r for r in rows if r["y"] == y]
        cut = np.percentile([r["w"] for r in ys], [20, 40, 60, 80])
        for r in ys:
            r["q"] = int(np.searchsorted(cut, r["w"], side="right"))
    print(f"hospital-base-years {len(rows)}, hospitals {len({r['c'] for r in rows})}")
    for q in range(5):
        x = [r for r in rows if r["q"] == q]
        print(f"  wear quintile {q + 1}: wear median {np.median([r['w'] for r in x]):.2f}, 3-yr purchases / opex median {np.median([r['A'] for r in x]):.4f}"
              f" mean {np.mean([r['A'] for r in x]):.4f}")
    top = [r for r in rows if r["q"] == 4]; mid = [r for r in rows if r["q"] == 2]
    d = np.median([r["A"] for r in top]) / np.median([r["A"] for r in mid]) - 1
    lo, hi = boot([r["A"] for r in top], [r["A"] for r in mid], [r["c"] for r in top], [r["c"] for r in mid])
    print(f"top vs middle: {d:+.1%} (95% range {lo:+.1%} to {hi:+.1%})")
    # placebo: shuffle wear within year x band
    pl = []
    for _ in range(200):
        g = collections.defaultdict(list)
        for r in rows: g[(r["y"], r["band"])].append(r)
        tq, mq = [], []
        for k, v in g.items():
            A = np.array([r["A"] for r in v]); W = rng.permutation([r["w"] for r in v])
            for yy in [k[0]]:
                pass
            cut = np.percentile(W, [40, 60, 80])
            tq += list(A[W > cut[2]]); mq += list(A[(W > cut[0]) & (W <= cut[1])])
        pl.append(np.median(tq) / np.median(mq) - 1)
    print(f"placebo (shuffled within year x bed band): median {np.median(pl):+.1%}, 95% {np.percentile(pl, 2.5):+.1%} to {np.percentile(pl, 97.5):+.1%}")
    # stays worn
    W = {(r["c"], r["y"]): r["w"] for r in rows}
    allw = {}
    for (c, y), h in H.items():
        if wear_ok(h, chow): allw[(c, y)] = h["a"] / h["g"]
    cuts = {y: np.percentile([v for (c, yy), v in allw.items() if yy == y], 80) for y in range(2014, 2025)}
    for lag in (3, 5):
        x = [(r["c"], r["y"]) for r in top if (r["c"], r["y"] + lag) in allw]
        print(f"top quintile still top {lag} years later: {np.mean([allw[(c, y + lag)] >= cuts[y + lag] for c, y in x]):.0%} (n {len(x)})")
    print("bias checks: top vs middle ratio of medians")
    for name, key in (("bed band", "band"), ("system", "sys")):
        for v in sorted({r[key] for r in rows}, key=str):
            t = [r["A"] for r in top if r[key] == v]; m = [r["A"] for r in mid if r[key] == v]
            if len(t) > 30 and len(m) > 30: print(f"  {name}={v}: {np.median(t) / np.median(m) - 1:+.1%} (n {len(t)}/{len(m)})")
    mm = [r for r in rows if r["m"] is not None]; c3 = np.percentile([r["m"] for r in mm], [33, 67])
    for i, lab in enumerate(("low margin", "mid margin", "high margin")):
        f = lambda r: (r["m"] is not None) and int(np.searchsorted(c3, r["m"])) == i
        t = [r["A"] for r in top if f(r)]; m = [r["A"] for r in mid if f(r)]
        print(f"  {lab}: {np.median(t) / np.median(m) - 1:+.1%} (n {len(t)}/{len(m)})")
    for lab, v in (("nonprofit", ("1", "2")), ("for-profit", ("4", "5", "6")), ("government", ("7", "8", "9", "10", "11", "12", "13"))):
        t = [r["A"] for r in top if str(r["ctrl"]) in v]; m = [r["A"] for r in mid if str(r["ctrl"]) in v]
        if len(t) > 30 and len(m) > 30: print(f"  {lab}: {np.median(t) / np.median(m) - 1:+.1%} (n {len(t)}/{len(m)})")


if __name__ == "__main__":
    main()
