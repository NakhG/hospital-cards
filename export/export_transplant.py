"""Transplant programs: organ acquisition cost benchmarked against comparable programs.

    python export/export_transplant.py

Peers   For each program (hospital and organ) and year, the 10 programs of the
        same organ and year most like it on volume (usable organs), share
        transplanted here, share bought from procurement organizations,
        living-donor share, hospital beds and teaching intensity. Never on cost.
Gap     (cost per usable organ - peers' median) x usable organs, in dollars.
        Medicare reimburses its share of reasonable acquisition cost, so the
        card also shows how much of the gap falls on other payers.
Turnaround  A program 15%+ above its peers that was within 5% three years later.

Writes site/data/transplant/{programs,insights}.json.
"""
import collections
import datetime
import json
import os
import pathlib

import duckdb
import numpy as np
from sklearn.neighbors import NearestNeighbors

REPO = pathlib.Path(__file__).resolve().parent.parent
DATA = pathlib.Path(os.environ.get("HC_DATA_DIR", pathlib.Path.home() / "hc-data"))
WAREHOUSE = pathlib.Path(os.environ.get("HC_WAREHOUSE", DATA / "warehouse.duckdb"))
OUT = REPO / "site" / "data" / "transplant"
K = 10
ABOVE, CLOSED, HORIZON = 0.15, 0.05, 3
EXTREME_LOW, EXTREME_HIGH = -0.6, 1.5
FEATS = ["log_usable", "share_transplanted", "share_from_opo", "living_share", "log_beds", "residents_per_bed"]
MIN_ORGANS = 5               # programs with fewer usable organs are too small to benchmark


def r4(v):
    if v is None or not np.isfinite(v):
        return None
    return float(f"{v:.4g}")


def write(path, obj):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, separators=(",", ":"), sort_keys=True, allow_nan=False,
                               default=lambda o: o.item() if hasattr(o, "item") else str(o)) + "\n",
                    encoding="utf-8", newline="\n")
    return path.stat().st_size


def scale(X):
    med = np.median(X, axis=0)
    q75, q25 = np.percentile(X, [75, 25], axis=0)
    return np.clip((X - med) / np.where(q75 > q25, q75 - q25, 1.0), -3, 3)


def main():
    con = duckdb.connect(str(WAREHOUSE), read_only=True)
    rows = con.sql("""
        select t.program_year_id, t.ccn, t.file_year, t.organ, t.is_partial_year, t.beds, t.residents_per_bed,
               t.acquisition_cost, t.usable_organs, t.transplanted, t.acquired, t.from_opo, t.acquired_living,
               m.cost_per_usable_organ, m.cost_per_transplant, m.share_from_opo, m.share_transplanted,
               m.living_donor_share, m.medicare_share,
               m.cost_per_usable_organ_implausible, h.hospital_name, h.city, h.state
        from fct_transplant_program_year t
        join transplant_program_metrics m using (program_year_id)
        join fct_hospital_year h using (hospital_year_id)
        order by t.ccn, t.organ, t.file_year
    """).fetchall()
    con.close()
    cols = ["id", "ccn", "year", "organ", "partial", "beds", "rpb", "cost", "usable", "transplanted", "acquired",
            "from_opo", "living", "cpu", "cpt", "s_opo", "s_tx", "s_living", "s_medicare", "implausible",
            "name", "city", "state"]
    D = {c: [r[i] for i in range(len(rows)) for r in [rows[i]]] for c in []}
    D = {c: np.array([r[i] for r in rows], dtype=object) for i, c in enumerate(cols)}
    num = lambda c: np.array([np.nan if v is None else float(v) for v in D[c]])
    n = len(rows)
    year = num("year").astype(int)
    organ = D["organ"].astype(str)
    ccn = D["ccn"].astype(str)
    cpu, usable, cost = num("cpu"), num("usable"), num("cost")
    X = np.column_stack([
        np.log(np.where(usable > 0, usable, np.nan)), num("s_tx"), num("s_opo"), num("s_living"),
        np.log(np.where(num("beds") > 0, num("beds"), np.nan)), np.clip(num("rpb"), 0, 1.5)])
    ok = (~np.array([bool(v) for v in D["partial"]]) & ~np.array([bool(v) for v in D["implausible"]])
          & (usable >= MIN_ORGANS) & (cost > 0) & np.isfinite(cpu) & np.isfinite(X).all(axis=1))

    # ---- peers within organ and year
    peer_med = np.full(n, np.nan)
    peers = [None] * n
    for o in np.unique(organ):
        for y in np.unique(year):
            g = np.where(ok & (organ == o) & (year == y))[0]
            if len(g) < K + 5:
                continue
            Z = scale(X[g])
            _, idx = NearestNeighbors(n_neighbors=K + 1).fit(Z).kneighbors(Z)
            for row, cand in zip(g, idx):
                cand = [g[c] for c in cand if g[c] != row][:K]
                peer_med[row] = np.median(cpu[cand])
                peers[row] = cand
    gap = cpu / peer_med - 1
    extreme = (gap < EXTREME_LOW) | (gap > EXTREME_HIGH)
    usable_gap = ok & np.isfinite(gap) & ~extreme

    # does the peer median explain cost better than the organ-year median?
    check = {}
    for o in np.unique(organ):
        m = usable_gap & (organ == o)
        if m.sum() < 100:
            continue
        y = np.log(cpu[m])
        base = np.array([np.median(np.log(cpu[ok & (organ == o) & (year == v)])) for v in year[m]])
        ss = ((y - y.mean()) ** 2).sum()
        check[o] = {"n": int(m.sum()), "r2_peer_median": r4(1 - ((y - np.log(peer_med[m])) ** 2).sum() / ss),
                    "r2_organ_year_median": r4(1 - ((y - base) ** 2).sum() / ss)}

    # ---- turnaround episodes
    pos = {(c, o, y): i for i, (c, o, y) in enumerate(zip(ccn, organ, year))}
    episodes = collections.defaultdict(list)
    for i in np.where(usable_gap & (gap >= ABOVE))[0]:
        j = pos.get((ccn[i], organ[i], year[i] + HORIZON))
        # moves this large are usually a change in how costs were reported, not in how the program ran
        if j is None or not usable_gap[j] or not (0.5 <= cpu[j] / cpu[i] <= 2.0) or gap[j] < -0.4:
            continue
        episodes[organ[i]].append((i, j))

    def ep(i, j):
        return {"ccn": ccn[i], "name": D["name"][i], "state": D["state"][i], "from_year": int(year[i]),
                "to_year": int(year[j]), "gap_from": r4(gap[i]), "gap_to": r4(gap[j]),
                "cpu_from": r4(cpu[i]), "cpu_to": r4(cpu[j])}

    # ---- programs
    programs = {}
    by_prog = collections.defaultdict(list)
    for i in range(n):
        by_prog[(ccn[i], organ[i])].append(i)
    for (c, o), idx in by_prog.items():
        last = idx[-1]
        key = f"{c}-{o}"
        p = {"ccn": c, "organ": o, "name": D["name"][last], "city": D["city"][last], "state": D["state"][last],
             "years": [int(year[i]) for i in idx],
             "cpu": [r4(cpu[i]) for i in idx], "cpt": [r4(num_i) for num_i in num("cpt")[idx]],
             "peer": [r4(peer_med[i]) if usable_gap[i] else None for i in idx],
             "extreme": [bool(extreme[i]) for i in idx],
             "usable": [r4(usable[i]) for i in idx], "transplanted": [r4(v) for v in num("transplanted")[idx]],
             "cost": [r4(cost[i]) for i in idx],
             "s_opo": [r4(v) for v in num("s_opo")[idx]], "s_tx": [r4(v) for v in num("s_tx")[idx]],
             "s_living": [r4(v) for v in num("s_living")[idx]], "s_medicare": [r4(v) for v in num("s_medicare")[idx]]}
        latest = next((i for i in reversed(idx) if usable_gap[i]), None)
        if latest is not None:
            p["peers"] = {"year": int(year[latest]),
                          "list": [{"ccn": ccn[q], "name": D["name"][q], "state": D["state"][q],
                                    "usable": r4(usable[q]), "cpu": r4(cpu[q])} for q in peers[latest]]}
            if gap[latest] >= ABOVE:
                Zq = X[latest]
                eps = [e for e in episodes[o] if ccn[e[0]] != c]
                if eps:
                    E = np.array([X[e[0]] for e in eps])
                    med = np.median(E, axis=0)
                    span = np.where(np.ptp(E, axis=0) > 0, np.percentile(E, 75, axis=0) - np.percentile(E, 25, axis=0), 1.0)
                    span = np.where(span > 0, span, 1.0)
                    d = np.abs((E - Zq) / span).sum(axis=1)
                    order = np.argsort(d, kind="stable")
                    seen, near = set(), []
                    for k in order:
                        h = ccn[eps[k][0]]
                        if h in seen:
                            continue
                        seen.add(h)
                        near.append(eps[k])
                        if len(near) == 20:
                            break
                    closers = sorted([e for e in near if gap[e[1]] <= CLOSED], key=lambda e: gap[e[1]] - gap[e[0]])[:3]
                    p["turnaround"] = {"n": len(near), "closed": sum(gap[e[1]] <= CLOSED for e in near),
                                       "examples": [ep(*e) for e in closers]}
        programs[key] = p

    # ---- insights
    latest_year = int(year.max())
    ins = {"year": latest_year, "organs": {}, "checks": check}
    for o in sorted(np.unique(organ)):
        trend = {}
        for y in range(int(year.min()), latest_year + 1):
            m = ok & (organ == o) & (year == y) & np.isfinite(num("cpt"))
            if m.sum() >= 10:
                trend[str(y)] = r4(np.median(num("cpt")[m]))
        m = usable_gap & (organ == o) & (year == latest_year)
        dollars = (cpu[m] - peer_med[m]) * usable[m]
        spread = np.percentile(cpu[ok & (organ == o) & (year == latest_year)], [10, 90]) if (ok & (organ == o) & (year == latest_year)).sum() >= 10 else [np.nan, np.nan]
        leads = sorted(np.where(m)[0], key=lambda i: -(cpu[i] - peer_med[i]) * usable[i])[:8]
        eps = episodes[o]
        ins["organs"][o] = {
            "programs": int((organ[ok] == o).sum() and (ok & (organ == o) & (year == latest_year)).sum()),
            "trend_cost_per_transplant": trend,
            "p10_cpu": r4(spread[0]), "p90_cpu": r4(spread[1]),
            "above_15": int((gap[m] >= ABOVE).sum()),
            "gap_dollars": r4(float(dollars[dollars > 0].sum())) if m.any() else None,
            "episodes": len(eps), "closed_share": r4(np.mean([gap[e[1]] <= CLOSED for e in eps])) if eps else None,
            "leads": [{"ccn": ccn[i], "name": D["name"][i], "state": D["state"][i], "gap": r4(gap[i]),
                       "dollars": r4((cpu[i] - peer_med[i]) * usable[i]), "cpu": r4(cpu[i]), "peer": r4(peer_med[i]),
                       "medicare_share": r4(num("s_medicare")[i])} for i in leads],
        }

    by_ccn = collections.defaultdict(list)
    for p in programs.values():
        by_ccn[p["ccn"]].append(p["organ"])
    sizes = {"programs.json": write(OUT / "programs.json", programs),
             "by_ccn.json": write(OUT / "by_ccn.json", {k: sorted(v) for k, v in sorted(by_ccn.items())}),
             "insights.json": write(OUT / "insights.json", {**ins, "built": datetime.date.today().isoformat(),
                                                             "method": {"k": K, "above": ABOVE, "closed": CLOSED,
                                                                        "horizon": HORIZON, "min_organs": MIN_ORGANS}})}
    print(f"transplant: {len(programs):,} programs, {sum(sizes.values()) / 1e6:.1f} MB; peer fit: {json.dumps(check)}")


if __name__ == "__main__":
    main()
