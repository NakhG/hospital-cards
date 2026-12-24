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


# Intent: separate what a transplant program controls from what comes with its region's organ supplier.
# Method: remove what volume and organ source explain, then ask how much of the rest is shared by
# programs with the same supplier. Suppliers with few programs are pulled toward the average, because
# their figures are mostly noise.
def opo_effects(D, ok, organ_name, years=(2019, 2024), min_programs=4):
    """How much a program's cost follows its procurement organization.

    Within one organ: log cost per usable organ, net of the organ-year mean and of
    what volume and organ sources explain (least squares), averaged per program.
    A one-way random-effects model gives the between-OPO share of program
    variation and each OPO's effect, shrunk toward zero by its program count.
    Returns (share, effects for OPOs with at least min_programs programs).
    """
    num = lambda c: np.array([np.nan if v is None else float(v) for v in D[c]])
    year = num("year").astype(int)
    m = ok & (D["organ"].astype(str) == organ_name) & (year >= years[0]) & (year <= years[1]) & \
        np.array([c is not None for c in D["opo_code"]])
    y = np.log(num("cpu")[m])
    yr = year[m]
    for v in np.unique(yr):
        y[yr == v] -= y[yr == v].mean()
    X = np.column_stack([np.ones(m.sum()), np.log(num("usable")[m]), num("s_opo")[m], num("s_tx")[m], num("s_living")[m]])
    keep = np.isfinite(X).all(axis=1)
    resid = np.full(m.sum(), np.nan)
    resid[keep] = y[keep] - X[keep] @ np.linalg.lstsq(X[keep], y[keep], rcond=None)[0]
    prog = collections.defaultdict(list)
    for c, o, v in zip(D["ccn"][m], D["opo_code"][m], resid):
        if np.isfinite(v):
            prog[(c, o)].append(v)
    by_opo = collections.defaultdict(list)
    for (c, o), v in sorted(prog.items()):
        by_opo[o].append(float(np.mean(v)))
    groups = list(by_opo.values())
    N, k = sum(map(len, groups)), len(groups)
    grand = np.mean([x for g in groups for x in g])
    msb = sum(len(g) * (np.mean(g) - grand) ** 2 for g in groups) / (k - 1)
    msw = sum(((np.array(g) - np.mean(g)) ** 2).sum() for g in groups) / (N - k)
    n0 = (N - sum(len(g) ** 2 for g in groups) / N) / (k - 1)
    tau2 = max((msb - msw) / n0, 0.0)
    share = tau2 / (tau2 + msw) if tau2 + msw > 0 else 0.0
    names = {c: (n, t) for c, n, t in zip(D["opo_code"], D["opo_name"], D["opo_tier"]) if c}
    effects = []
    for o, g in sorted(by_opo.items()):
        if len(g) < min_programs:
            continue
        shrunk = np.mean(g) * tau2 / (tau2 + msw / len(g)) if tau2 > 0 else 0.0
        effects.append({"opo_code": o, "opo_name": names[o][0] or f"{o} (not in the CMS performance report)", "tier": names[o][1], "programs": len(g),
                        "effect": r4(np.exp(shrunk) - 1), "effect_raw": r4(np.exp(np.mean(g)) - 1)})
    effects.sort(key=lambda e: -e["effect"])
    return {"share": r4(share), "programs": N, "opos": k, "effects": effects}


# Two follow-ups: whether a costly supplier shows up in its programs' costs, and how many organs a
# hospital acquires and then sends on to someone else.
def opo_costs_and_passed_on(ins):
    """What OPOs spend (fct_opo_cost_year) and organs transplant centers pass on.

    OPO cost per viable organ: Worksheet B total cost for the organ over organs
    retrieved less nonviable. Trend: median across OPOs, full-year reports, years
    with 45 or more OPOs filed. Latest: every OPO's full-year report for the last year in the trend (one year, so rising costs do not mix).
    Test: across OPOs serving four or more kidney programs, rank correlation of the
    OPO's own mean cost per viable kidney (2019 to 2024) with the estimated effect
    of being in its area on programs' kidney cost (opo_effects, unshrunk).

    Passed on (Worksheet D-4 Part IV): organs a transplant center acquired and sent
    to other centers or OPOs = disposed - transplanted - research - unusable. Under
    CMS guidance these count as Medicare usable organs; HHS OIG (OAS-25-07-124,
    September 2026) estimated Medicare paid about $380M over 2017 to 2022 for organs
    not used in Medicare transplants. A program-year whose passed-on count is
    negative or exceeds the organs it acquired is a misfiled report (six 2015
    reports list tens of thousands of organs) and is left out of every count.
    """
    con = duckdb.connect(str(WAREHOUSE), read_only=True)
    trend_rows = con.sql("""
        select file_year, count(*), median(cost_per_viable_kidney), median(cost_per_viable_liver),
               median(cost_per_viable_heart), median(cost_per_viable_lung), sum(kidneys_viable), sum(total_cost)
        from fct_opo_cost_year where not is_partial_year group by 1 having count(*) >= 45 order by 1""").fetchall()
    ly = max(r[0] for r in trend_rows)
    latest = con.sql(f"""
        select l.opo_code, o.opo_name, o.tier_2023, l.file_year, l.cost_per_viable_kidney, l.kidneys_viable,
               l.kidneys_exported, l.cost_per_viable_liver, l.cost_per_viable_heart, l.cost_per_viable_lung, l.total_cost
        from fct_opo_cost_year l left join stg_opo o using (opo_code)
        where not l.is_partial_year and l.opo_code is not null and l.file_year = {ly}
        order by l.cost_per_viable_kidney desc nulls last, l.opo_code""").fetchall()
    mean_cost = dict(con.sql("""
        select opo_code, avg(cost_per_viable_kidney) from fct_opo_cost_year
        where not is_partial_year and opo_code is not null and file_year between 2019 and 2024 group by 1""").fetchall())
    po = con.sql("""
        select file_year, organ, sum(acquired), sum(transplanted),
               sum(disposed - transplanted - coalesce(research, 0) - coalesce(unusable, 0)),
               sum(usable_organs), sum(medicare_usable_organs)
        from fct_transplant_program_year where not is_partial_year and file_year >= 2013
          and disposed - transplanted - coalesce(research, 0) - coalesce(unusable, 0) between 0 and acquired
        group by 1, 2 order by 1, 2""").fetchall()
    per_prog = con.sql("""
        select ccn, organ, file_year, acquired, transplanted,
               disposed - transplanted - coalesce(research, 0) - coalesce(unusable, 0)
        from fct_transplant_program_year where not is_partial_year and file_year >= 2019
          and disposed - transplanted - coalesce(research, 0) - coalesce(unusable, 0) between 0 and acquired
        order by 1, 2, 3""").fetchall()
    con.close()

    trend = {str(y): {"opos": n, "kidney": r4(k), "liver": r4(lv), "heart": r4(h), "lung": r4(lu),
                      "viable_kidneys": int(vk or 0), "total_cost": r4(tc)}
             for y, n, k, lv, h, lu, vk, tc in trend_rows}
    rows = [{"opo_code": c, "opo_name": nm, "tier": t, "year": y, "kidney": r4(k), "viable_kidneys": int(vk or 0),
             "exported_share": r4(ex / vk) if vk and ex is not None else None, "liver": r4(lv), "heart": r4(h), "lung": r4(lu), "total_cost": r4(tc)}
            for c, nm, t, y, k, vk, ex, lv, h, lu, tc in latest]
    test = None
    eff = (ins.get("opo") or {}).get("kidney") or {}
    pairs = [(mean_cost[e["opo_code"]], e["effect_raw"]) for e in eff.get("effects", [])
             if e.get("opo_code") in mean_cost and mean_cost[e["opo_code"]] is not None and e.get("effect_raw") is not None]
    if len(pairs) >= 10:
        a = np.array(pairs, dtype=float)
        ra, rb = np.argsort(np.argsort(a[:, 0])), np.argsort(np.argsort(a[:, 1]))
        rho = float(np.corrcoef(ra, rb)[0, 1])
        rng = np.random.default_rng(5)
        null = [np.corrcoef(ra, rng.permutation(rb))[0, 1] for _ in range(5000)]
        test = {"opos": len(pairs), "rank_corr": r4(rho), "share_of_shuffles_as_high": r4(float(np.mean(np.array(null) >= rho)))}
    costs = {"trend": trend, "latest": rows, "cost_vs_program_effect": test,
             "source": "CMS cost reports of independent OPOs (form CMS-216-94, HCRIS OPO94)"}

    by_year = collections.defaultdict(lambda: {"acquired": 0, "transplanted": 0, "passed_on": 0, "usable": 0, "medicare_usable": 0})
    by_year_kidney = {}
    for y, o, acq, tx, pas, us, mus in po:
        for key, bucket in ((str(y), by_year[str(y)]),):
            bucket["acquired"] += int(acq or 0); bucket["transplanted"] += int(tx or 0); bucket["passed_on"] += int(pas or 0)
            bucket["usable"] += int(us or 0); bucket["medicare_usable"] += int(mus or 0)
        if o == "kidney":
            by_year_kidney[str(y)] = {"acquired": int(acq or 0), "transplanted": int(tx or 0), "passed_on": int(pas or 0)}
    passed = {"all_organs": dict(by_year), "kidney": by_year_kidney,
              "oig": {"estimate": 379.9e6, "low": 220.4e6, "high": 539.4e6, "years": "2017 to 2022", "report": "OAS-25-07-124",
                      "url": "https://oig.hhs.gov/reports/all/2026/conflicting-cms-guidance-and-federal-statutory-requirements-cost-medicare-380-million-over-a-6-year-period-for-organs-not-transplanted-into-medicare-enrollees/"}}
    by_prog = collections.defaultdict(dict)
    for c, o, y, acq, tx, pas in per_prog:
        by_prog[f"{c}|{o}"][str(y)] = [int(acq or 0), int(tx or 0), int(pas or 0)]
    return costs, passed, dict(sorted(by_prog.items()))


def main():
    con = duckdb.connect(str(WAREHOUSE), read_only=True)
    rows = con.sql("""
        select t.program_year_id, t.ccn, t.file_year, t.organ, t.is_partial_year, t.beds, t.residents_per_bed,
               t.acquisition_cost, t.usable_organs, t.transplanted, t.acquired, t.from_opo, t.acquired_living,
               m.cost_per_usable_organ, m.cost_per_transplant, m.share_from_opo, m.share_transplanted,
               m.living_donor_share, m.medicare_share,
               m.cost_per_usable_organ_implausible, h.hospital_name, h.city, h.state,
               o.opo_code, o.opo_name, o.opo_tier
        from fct_transplant_program_year t
        join transplant_program_metrics m using (program_year_id)
        join fct_hospital_year h using (hospital_year_id)
        left join dim_transplant_hospital_opo o on o.ccn = t.ccn
        order by t.ccn, t.organ, t.file_year
    """).fetchall()
    con.close()
    cols = ["id", "ccn", "year", "organ", "partial", "beds", "rpb", "cost", "usable", "transplanted", "acquired",
            "from_opo", "living", "cpu", "cpt", "s_opo", "s_tx", "s_living", "s_medicare", "implausible",
            "name", "city", "state", "opo_code", "opo_name", "opo_tier"]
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
    # Compare only within the same organ and year. A heart and a kidney have nothing in common on cost,
    # and prices rise every year.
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
    # Does choosing peers earn its complexity? Compare it with the simplest alternative, the median for
    # that organ and year, and save both results.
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
    # One record per program with every year in it, so a page can draw the history without another
    # request.
    programs = {}
    by_prog = collections.defaultdict(list)
    for i in range(n):
        by_prog[(ccn[i], organ[i])].append(i)
    for (c, o), idx in by_prog.items():
        last = idx[-1]
        key = f"{c}-{o}"
        p = {"ccn": c, "organ": o, "name": D["name"][last], "city": D["city"][last], "state": D["state"][last],
             "opo": {"code": D["opo_code"][last], "name": D["opo_name"][last] or f"{D['opo_code'][last]} (not in the CMS performance report)", "tier": D["opo_tier"][last]} if D["opo_code"][last] else None,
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
        # cost per usable organ, adult programs only (children's hospitals: provider numbers XX3300-XX3399)
        adult = np.array([not (len(c) == 6 and c[2:4] == "33") for c in ccn])
        trend_u = {}
        for y in range(int(year.min()), latest_year + 1):
            m = ok & adult & (organ == o) & (year == y) & np.isfinite(cpu)
            if m.sum() >= 10:
                trend_u[str(y)] = r4(np.median(cpu[m]))
        m = usable_gap & (organ == o) & (year == latest_year)
        dollars = (cpu[m] - peer_med[m]) * usable[m]
        spread = np.percentile(cpu[ok & (organ == o) & (year == latest_year)], [10, 90]) if (ok & (organ == o) & (year == latest_year)).sum() >= 10 else [np.nan, np.nan]
        leads = sorted(np.where(m)[0], key=lambda i: -(cpu[i] - peer_med[i]) * usable[i])[:8]
        eps = episodes[o]
        ins["organs"][o] = {
            "programs": int((organ[ok] == o).sum() and (ok & (organ == o) & (year == latest_year)).sum()),
            "trend_cost_per_transplant": trend,
            "trend_cost_per_usable_adult": trend_u,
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
    ins["opo"] = {o: opo_effects(D, ok, o) for o in ("kidney", "liver", "heart", "lung", "pancreas")}
    # Does the federal tier predict cost? Compare tier 1 OPOs with the rest, kidney, permuting tiers across OPOs.
    kid = [e for e in opo_effects(D, ok, "kidney", min_programs=1)["effects"] if e["tier"] is not None]
    # Does the federal performance tier line up with cost? Shuffle the tiers many times and count how
    # often chance gives a gap this large.
    if kid:
        rng = np.random.default_rng(3)
        eff = np.log(1 + np.array([e["effect_raw"] for e in kid]))
        tier = np.array([e["tier"] for e in kid])
        diff = eff[tier == 1].mean() - eff[tier != 1].mean()
        perm = [(lambda t: eff[t == 1].mean() - eff[t != 1].mean())(rng.permutation(tier)) for _ in range(5000)]
        ins["opo_tier_test"] = {"organ": "kidney", "tier1_vs_rest": r4(np.exp(diff) - 1),
                                "share_of_shuffles_as_low": r4(float(np.mean(np.array(perm) <= diff))),
                                "opos_tier1": int((tier == 1).sum()), "opos_other": int((tier != 1).sum())}
    ins["opo_costs"], ins["passed_on"], passed_by_program = opo_costs_and_passed_on(ins)
    sizes = {"programs.json": write(OUT / "programs.json", programs),
             "passed_on.json": write(OUT / "passed_on.json", passed_by_program),
             "by_ccn.json": write(OUT / "by_ccn.json", {k: sorted(v) for k, v in sorted(by_ccn.items())}),
             "insights.json": write(OUT / "insights.json", {**ins, "built": datetime.date.today().isoformat(),
                                                             "method": {"k": K, "above": ABOVE, "closed": CLOSED,
                                                                        "horizon": HORIZON, "min_organs": MIN_ORGANS}})}
    print(f"transplant: {len(programs):,} programs, {sum(sizes.values()) / 1e6:.1f} MB; peer fit: {json.dumps(check)}")


if __name__ == "__main__":
    main()
