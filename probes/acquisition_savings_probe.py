"""T27: after a hospital is bought by a different system, does its supply and drug cost per case fall against
similar hospitals that were not bought, and does the pre-deal gap predict how much?

    HC_DATA_DIR=<data folder> python -I probes/acquisition_savings_probe.py

Deals and controls: probes/acquisition_funnel.py rules. Measures: fct_supply_spend. Rules: THESIS_LOG.md T27.
"""
import collections
import importlib.util
import math
import os
import pathlib

import duckdb
import numpy as np

HERE = pathlib.Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location("fun", HERE / "acquisition_funnel.py")
fun = importlib.util.module_from_spec(spec)
spec.loader.exec_module(fun)
DATA = pathlib.Path(os.environ.get("HC_DATA_DIR", pathlib.Path.home() / "hc-data"))
rng = np.random.default_rng(27)
MEAS = ["M1", "M1raw", "M2", "M3", "M4", "M5"]


def load(con):
    """{ccn: {file_year: dict(measures, beds, teach, partial, b, e, ho, name)}}"""
    out = collections.defaultdict(dict)
    for r in con.execute("""
        select s.ccn, s.file_year, s.is_partial_year, f.fy_begin_date, f.fy_end_date, f.home_office_number, f.hospital_name,
               s.beds, s.residents_per_bed, s.adjusted_discharges, s.case_mix_index,
               s.supplies_implants_cost, s.drugs_cost, f.wksht_a_total_cost, s.operating_expense, f.home_office_name
        from fct_supply_spend s join fct_hospital_year f using (hospital_year_id)
        where s.facility_type = 'STH'""").fetchall():
        (ccn, y, part, b, e, ho, nm, beds, rpb, adj, cmi, sup, drg, tot, opx, hon) = r
        d = dict(partial=part, b=b, e=e, ho=ho, hon=hon, name=nm, beds=beds, teach=(rpb or 0) > 0)
        ok = lambda x: x is not None and x > 0
        sd = (sup or 0) + (drg or 0) if (sup is not None or drg is not None) else None
        d["M1"] = sd / (adj * cmi) if ok(sd) and ok(adj) and ok(cmi) else None
        d["M1raw"] = sd / adj if ok(sd) and ok(adj) else None
        d["M2"] = sup / (adj * cmi) if ok(sup) and ok(adj) and ok(cmi) else None
        d["M3"] = drg / (adj * cmi) if ok(drg) and ok(adj) and ok(cmi) else None
        d["M4"] = sd / tot if ok(sd) and ok(tot) else None
        d["M5"] = opx / adj if ok(opx) and ok(adj) else None
        out[ccn][y] = d
    return out


def band(b):
    return None if b is None else 0 if b < 100 else 1 if b < 300 else 2


def quintile_maps(S, years, meas):
    """{year: (cuts)} of each measure among all full-year STH reports."""
    q = {}
    for y in years:
        v = [S[c][y][meas] for c in S if y in S[c] and not S[c][y]["partial"] and S[c][y][meas]]
        q[y] = np.percentile(v, [20, 40, 60, 80]) if len(v) > 50 else None
    return q


def main():
    con = duckdb.connect(str(DATA / "warehouse.duckdb"), read_only=True)
    H = fun.hy(con)
    ev = fun.events(con, H)
    S = load(con)
    chow = {e["seller"] for e in ev} | {e["buyer"] for e in ev}

    # control pool: never in the ownership file, one home office (or none) 2013-2024
    pool = []
    for c, yrs in S.items():
        if c in chow:
            continue
        hos = {yrs[y]["ho"] or "none" for y in yrs if 2013 <= y <= 2024}
        if len(hos) == 1:
            pool.append(c)
    print(f"control pool: {len(pool):,} short-term hospitals")

    # deals and their report slots
    deals = []
    for e in ev:
        if not (e["sth"] and e["same_ccn"] and e["post_ho"] and e["post_ho"] != e["pre_ho"] and 2016 <= e["d"].year <= 2022):
            continue
        yrs = S.get(e["seller"], {})
        pre = [y for y in sorted(yrs) if yrs[y]["e"] and yrs[y]["e"] < e["d"] and not yrs[y]["partial"]]
        post = [y for y in sorted(yrs) if yrs[y]["b"] and yrs[y]["b"] > e["d"] and not yrs[y]["partial"]]
        if len(pre) >= 2 and len(post) >= 3:
            deals.append(dict(e, ccn=e["seller"], t2=pre[-2], t1=pre[-1], p=post[:3], pre_all=pre))
    print(f"deals with slots: {len(deals)}")

    # 340B status change within two years of the deal
    sp = collections.defaultdict(list)
    for c, s, en in con.execute("select ccn, start_date, coalesce(end_date, date '2100-01-01') from stg_340b_spell").fetchall():
        sp[c].append((s, en))

    def in340(c, d):
        return any(s <= d <= en for s, en in sp.get(c, []))

    import datetime
    for d in deals:
        d0 = d["d"]
        d["b340chg"] = in340(d["ccn"], d0 - datetime.timedelta(days=730)) != in340(d["ccn"], d0 + datetime.timedelta(days=730))

    qmaps = {m: quintile_maps(S, range(2011, 2025), m) for m in ("M1",)}

    def cell(c, y):
        r = S[c].get(y)
        if not r or r["partial"] or not r["M1"] or qmaps["M1"][y] is None or band(r["beds"]) is None:
            return None
        return (band(r["beds"]), r["teach"], int(np.searchsorted(qmaps["M1"][y], r["M1"])))

    def change(c, y1, posts, m):
        r1 = S[c].get(y1)
        pv = [S[c][y][m] for y in posts if y in S[c] and not S[c][y]["partial"] and S[c][y][m]]
        if not r1 or r1["partial"] or not r1[m] or len(pv) < len(posts):
            return None
        return math.log(np.mean(pv)) - math.log(r1[m])

    def effects(m, slot="main", shift=0):
        out = []
        for d in deals:
            t2, t1 = d["t2"] - shift, d["t1"] - shift
            if slot == "main":
                posts = [y - shift for y in d["p"][1:3]]
            elif slot == "y1":
                posts = [d["p"][0] - shift]
            else:
                posts = [d["p"][2] - shift]
            if shift:  # mirror: fake windows must lie before the deal
                posts = [y for y in posts if y in d["pre_all"]]
                if not posts or t2 not in S[d["ccn"]]:
                    continue
            k = cell(d["ccn"], t2)
            ch = change(d["ccn"], t1, posts, m)
            if k is None or ch is None:
                continue
            cc = [change(c, t1, posts, m) for c in pool if cell(c, t2) == k]
            cc = [x for x in cc if x is not None]
            if len(cc) < 5:
                continue
            out.append(dict(d=d, eff=ch - np.mean(cc), ch=ch, ctl=np.mean(cc), nctl=len(cc), k=k, t2=t2, posts=posts))
        return out

    def boot_mean(rows, B=2000):
        by = collections.defaultdict(list)
        for r in rows:
            by[r["d"]["post_ho"]].append(r["eff"])
        ks = list(by)
        v = [np.mean([x for k in rng.choice(ks, len(ks)) for x in by[k]]) for _ in range(B)]
        return np.percentile(v, [2.5, 97.5])

    def show(label, rows):
        if not rows:
            print(f"  {label}: no rows")
            return None
        m = np.mean([r["eff"] for r in rows])
        lo, hi = boot_mean(rows)
        print(f"  {label}: effect {math.expm1(m):+.1%} (n {len(rows)}, buyers {len({r['d']['post_ho'] for r in rows})}; "
              f"deal {math.expm1(np.mean([r['ch'] for r in rows])):+.1%} vs controls {math.expm1(np.mean([r['ctl'] for r in rows])):+.1%}), "
              f"95% {math.expm1(lo):+.1%} to {math.expm1(hi):+.1%}")
        return m

    print("\nH1 main, M1 supplies+drugs per case-mix-adjusted adjusted discharge, post years 2-3 vs t-1")
    R = effects("M1")
    show("M1", R)
    print("  coverage: deals with an M1 effect", len(R), "of", len(deals))
    print("persistence")
    show("post year 1", effects("M1", "y1"))
    show("post year 3", effects("M1", "y3"))
    show("cohort 2016-2018", [r for r in R if r["d"]["d"].year <= 2018])
    show("cohort 2019-2022", [r for r in R if r["d"]["d"].year >= 2019])
    print("other measures")
    for m, lab in (("M1raw", "M1 without case mix"), ("M2", "M2 supplies and implants"), ("M3", "M3 drugs"),
                   ("M4", "M4 supplies+drugs share of total cost (booking check)"), ("M5", "M5 operating expense per adjusted discharge")):
        show(lab, effects(m))
    show("M3 drugs, no 340B change", [r for r in effects("M3") if not r["d"]["b340chg"]])
    print(f"  deals with a 340B status change within two years: {sum(d['b340chg'] for d in deals)}")
    print("mirror test: same machinery, every deal moved three years earlier")
    Rm = effects("M1", shift=3)
    show("mirror M1", Rm)
    top = collections.Counter(r["d"]["post_ho"] for r in R).most_common(1)[0][0]
    show("without the buyer with most deals", [r for r in R if r["d"]["post_ho"] != top])
    print("bias by size and teaching")
    for b in range(3):
        show(f"beds band {b}", [r for r in R if r["k"][0] == b])
    show("teaching", [r for r in R if r["k"][1]])
    show("non-teaching", [r for r in R if not r["k"][1]])

    print("\nH2 prediction: does the pre-deal gap predict the effect?")

    def buyer_gap(r):
        d, y = r["d"], r["t2"]
        v = [S[c][y]["M1"] for c in S if c != d["ccn"] and y in S[c] and S[c][y]["ho"] == d["post_ho"]
             and not S[c][y]["partial"] and S[c][y]["M1"]]
        return (math.log(S[d["ccn"]][y]["M1"]) - math.log(np.median(v)), len(v)) if len(v) >= 2 else (None, len(v))

    def cell_gap(r):
        y = r["t2"]
        v = [S[c][y]["M1"] for c in pool if cell(c, y) == r["k"]]
        return math.log(S[r["d"]["ccn"]][y]["M1"]) - math.log(np.median(v))

    def slope(rows, gf, B=2000):
        pts = [(gf(r), r["eff"], r["d"]["post_ho"]) for r in rows]
        pts = [(g if not isinstance(g, tuple) else g[0], e, k) for g, e, k in pts]
        pts = [p for p in pts if p[0] is not None]
        if len(pts) < 8:
            return None
        x, y = np.array([p[0] for p in pts]), np.array([p[1] for p in pts])
        b = np.polyfit(x, y, 1)[0]
        by = collections.defaultdict(list)
        for p in pts:
            by[p[2]].append(p)
        ks = list(by)
        v = []
        for _ in range(B):
            s = [p for k in rng.choice(ks, len(ks)) for p in by[k]]
            xs = np.array([p[0] for p in s])
            if xs.std() > 0:
                v.append(np.polyfit(xs, np.array([p[1] for p in s]), 1)[0])
        lo, hi = np.percentile(v, [2.5, 97.5])
        # a positive gap (target above) should give a negative effect: report -slope as "share of the gap closed"
        print(f"    share of gap closed {-b:.2f} (n {len(pts)}), 95% {-hi:.2f} to {-lo:.2f}")
        return -b

    print("  gap to the buyer's other hospitals:")
    slope(R, lambda r: buyer_gap(r))
    print(f"    deals whose buyer has 2+ other hospitals with M1: {sum(1 for r in R if buyer_gap(r)[0] is not None)}")
    print("  gap to similar hospitals (cell median):")
    slope(R, cell_gap)
    print("  mirror, buyer gap:")
    slope(Rm, lambda r: buyer_gap(r))
    print("  mirror, cell gap:")
    slope(Rm, cell_gap)

    print("\nanomaly check: ten largest and ten smallest effects (M1)")
    for r in sorted(R, key=lambda r: r["eff"])[:10] + sorted(R, key=lambda r: r["eff"])[-10:]:
        d, c = r["d"], r["d"]["ccn"]
        a, b = S[c][d["t1"]], S[c][d["p"][2]]
        print(f"  {c} {d['d']} beds {a['beds']}: effect {math.expm1(r['eff']):+.0%}; supplies {a['M2'] and round(a['M2'])}->{b['M2'] and round(b['M2'])},"
              f" drugs {a['M3'] and round(a['M3'])}->{b['M3'] and round(b['M3'])}, share {a['M4'] and round(a['M4'], 3)}->{b['M4'] and round(b['M4'], 3)};"
              f" {d['sn'][:30]} -> {(d['post_hon'] or '')[:30]}")
    vals = [r["eff"] for r in R]
    print("  effect percentiles p1 p5 p25 p50 p75 p95 p99:", [f"{math.expm1(x):+.0%}" for x in np.percentile(vals, [1, 5, 25, 50, 75, 95, 99])])


if __name__ == "__main__":
    main()
