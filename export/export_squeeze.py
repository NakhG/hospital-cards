"""Margin stress test: how exposed is each general acute hospital to one year of pressure?

    python export/export_squeeze.py

Writes site/data/squeeze/:
  hospitals.json   one row per current general acute hospital (columns + rows)
  systems.json     health systems with 5+ benchmarked hospitals
  summary.json     assumptions (from dbt/seeds/squeeze_assumptions.csv), insights, coverage

A stress test, not a forecast: one year's pressure on each hospital's latest cost report.
Revenue and every cost other than supplies and drugs are assumed to grow at the same rate
(revenue_growth); supply and drug prices rise at their own rates, Medicaid revenue is cut and
Medicare's 2027 outpatient rule applies. Only the excess over revenue growth is a shock.

Formulas (site/sections/squeeze-math.js mirrors these exactly; change both together.
Parity is checked in the browser: the Hospitals page recomputes the headline and
curve from hospitals.json at the default assumptions and compares to summary.json.)
  Inputs per hospital, whole dollars as filed:
    npr  net patient revenue          oi  operating income on patient services
    s    supplies and implants        d   drugs and pharmacy
    m    net Medicaid revenue (null if missing or above npr)
    gp   net supply+drug gap against peers, floored at 0 (null if not measured)
    gs   gap against the system's best-quartile hospital, floored at 0 (null if
         the system has under 5 benchmarked hospitals or the hospital is standalone)
    o340 net effect of Medicare's CY2027 outpatient rule beyond the 2.3% update, dollars
         a year, positive = loss, from CMS's hospital-level impact file (null where the
         hospital is not in it; counted as 0). See opps_340b_rule().
    ot   other income (investments, donations, grants, cafeteria, parking), dollars
    dc   days of cash on hand: (cash + temporary investments) / (operating expense per day)
    sg   supply gap against peers in dollars, signed; the offset uses max(0, sg)
  Assumptions a: supply_price, drug_price, tariff_supply, medicaid_cut, revenue_growth,
    other_income (0 or 1), opps_340b.
    base   = oi + a.other_income * (ot or 0)          total margin by default
    shock  = s*(a.supply_price + a.tariff_supply - g) + d*(a.drug_price - g)
             + m*a.medicaid_cut*mf + a.opps_340b*o340,   g = a.revenue_growth
    mf     the state's share of the 2025 law's federal Medicaid cut over the national share
           (KFF's allocation of CBO's estimates, dbt/seeds/medicaid_cut_by_state.csv)
    after  = base - shock
    sf, df, sx, bm  supply flag, drug flag, supply dollars above the costliest-quarter level and
           benchmarked, from site/data/benchmark.json (export_benchmark.py, run first)
  Verdict, in order:
    incomplete  any of npr, oi, s, d, m is null, or npr <= 0
    below_gap   base < 0 and flagged on supplies (sf)
    losing      base < 0 otherwise (below zero before the shock)
    absorbs     after >= 0
    nogap       gp is null (turns negative; no peer gap measured)
    lean        gap_pct <= 0 (turns negative; at or below peers, nothing to close)
    short       otherwise (turns negative; closing the gap share is not enough)
  Turning negative means nogap, lean or short.
  Headline: among hospitals not incomplete and with base >= 0, the count that turn
  negative, the count of those flagged on supplies, and the count that turn negative with under
  90 days of cash (thin_cash).

Category split: sp and dp are supplies and drugs against peers (unit cost over
peer median, minus 1); sg and dg are the same in dollars at own volume, signed,
and sg + dg equals the signed combined gap. mixed is true when the two have
opposite signs and each is 15% or more from peers, which usually means cost is
booked on the other line.

Gap method (export/benchmark.py, case-mix peers): own supplies+drugs spend minus
peers' median unit cost times own volume, using only hospitals where both
categories are inside the booking-difference bounds. The price shock is applied
to the hospital's own spend; peers face it too, so the gap is left in today's
dollars. Peer and system offsets overlap and are never added together.
"""
import collections
import csv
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
OUT = REPO / "site" / "data" / "squeeze"
MIN_SYSTEM = 5
MODE = "cmi"
ABOVE = 0.15
NULL_DRAWS = 300
SUPPLY_CAPTURE = 0.52


def write(path, obj):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, separators=(",", ":"), sort_keys=True, allow_nan=False) + "\n",
                    encoding="utf-8", newline="\n")
    return path.stat().st_size


def dollars(v):
    return None if v is None or not np.isfinite(v) else int(round(float(v)))


def pct(v, nd=4):
    return None if v is None or not np.isfinite(v) else round(float(v), nd)


def assumptions():
    with open(REPO / "dbt" / "seeds" / "squeeze_assumptions.csv", encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    for r in rows:
        for k in ("default", "low", "high"):
            r[k] = float(r[k])
    return rows


# Intent: sort hospitals by what one year of pressure would do to them. The order of the checks matters:
# a hospital already below zero is reported as that, and never as a casualty of the scenario.
def verdict(h, a):
    """The formulas in the module docstring. h is a written hospital row (dict)."""
    npr, oi, s, d, m, gp = h["npr"], h["oi"], h["s"], h["d"], h["m"], h["gp"]
    if None in (npr, oi, s, d, m) or npr <= 0:
        return "incomplete", None, None
    g = a.get("revenue_growth", 0)
    base = oi + a.get("other_income", 0) * (h.get("ot") or 0)
    shock = (s * (a["supply_price"] + a["tariff_supply"] - g) + d * (a["drug_price"] - g) + m * a["medicaid_cut"] * (h.get("mf") or 1)
             + a.get("opps_340b", 0) * (h.get("o340") or 0))
    after = base - shock
    if base < 0:
        v = "below_gap" if h.get("sf") else "losing"
    elif after >= 0:
        v = "absorbs"
    elif not h.get("bm"):
        v = "nogap"
    elif h.get("sf"):
        v = "short"
    else:
        v = "lean"
    return v, shock, after


TURNS = ("nogap", "lean", "short")


# Count only the hospitals that cross from above zero to below it. Counting everyone below zero would
# credit the scenario with losses that were already there.
def headline(rows, a):
    vs = [verdict(h, a)[0] for h in rows]
    c = collections.Counter(vs)
    turn = sum(c[k] for k in TURNS)
    thin = sum(1 for h, v in zip(rows, vs) if v in TURNS and h.get("dc") is not None and h["dc"] < 90)
    return {"counts": dict(sorted(c.items())), "positive_before": c["absorbs"] + turn, "turn_negative": turn,
            "turn_negative_flagged": c["short"], "turn_negative_with_gap_measured": c["lean"] + c["short"],
            "thin_cash": thin}


# Intent: check that a health system's hospitals really are alike before saying anything about systems.
# Method: shuffle the same hospitals into random groups of the same sizes and see how often chance looks
# as tight.
def system_test(systems, rows):
    """Are a system's hospitals more alike than random groups of system hospitals?

    For systems with 5+ benchmarked hospitals: median spread between the 25th and
    75th percentile hospital, against NULL_DRAWS random regroupings of the same
    hospitals into groups of the same sizes. Also the share of variance that lies
    within systems. Same method as probes/system_spread_probe.py.
    """
    by = {r["ccn"]: r for r in rows}
    groups = [[by[c] for c in s["hospitals"] if by[c]["gap_pct"] is not None] for s in systems]
    groups = [g for g in groups if len(g) >= MIN_SYSTEM]
    sizes = [len(g) for g in groups]
    rng = np.random.default_rng(0)
    out = {"systems": len(groups), "draws": NULL_DRAWS}

    def spread(v):
        return float(np.subtract(*np.quantile(v, [0.75, 0.25])))

    for key, name in (("gap_pct", "combined"), ("sp", "supplies"), ("dp", "drugs")):
        vals = [np.array([h[key] for h in g], dtype=float) for g in groups]
        real = float(np.median([spread(v) for v in vals]))
        pool = np.concatenate(vals)
        sims = []
        for _ in range(NULL_DRAWS):
            p = rng.permutation(pool)
            k, ss = 0, []
            for s in sizes:
                ss.append(spread(p[k:k + s]))
                k += s
            sims.append(np.median(ss))
        sims = np.array(sims)
        means = np.array([v.mean() for v in vals])
        out[name] = {"real": round(real, 4), "random": round(float(np.median(sims)), 4),
                     "share_random_as_tight": round(float(np.mean(sims <= real)), 3),
                     "within_share": round(1 - float(means.var() / pool.var()), 3)}
        if name == "combined":   # every random draw, for the chart on the systems page
            out[name]["sims"] = [round(float(x), 4) for x in sims]
    return out


def spread_test(groups, draws=NULL_DRAWS, seed=0):
    """Median p75 - p25 spread of groups of 5+, against random regroupings of the same values."""
    groups = [np.array(g, dtype=float) for g in groups if len(g) >= MIN_SYSTEM]
    if len(groups) < 5:
        return None
    sp = lambda v: float(np.subtract(*np.quantile(v, [0.75, 0.25])))
    sizes = [len(g) for g in groups]
    real = float(np.median([sp(g) for g in groups]))
    pool = np.concatenate(groups)
    rng = np.random.default_rng(seed)
    sims = []
    for _ in range(draws):
        p = rng.permutation(pool)
        k, ss = 0, []
        for s in sizes:
            ss.append(sp(p[k:k + s]))
            k += s
        sims.append(np.median(ss))
    sims = np.array(sims)
    return {"systems": len(groups), "hospitals": int(sum(sizes)), "real": round(real, 4),
            "random": round(float(np.median(sims)), 4), "share_random_as_tight": round(float(np.mean(sims <= real)), 3)}


# The same test using a different, independent list of health systems, so the result doesn't rest on how
# one source defines a system.
def ownership_facts(hs, ahrq):
    """AHRQ Compendium 2023 systems and ownership (stg_ahrq_hospital).

    Level: median combined gap against peers by the ownership of the hospital's AHRQ
    system. Spread: the within-system test on AHRQ systems, overall and within each
    ownership type (random regroupings drawn from the same type). Agreement: how often
    hospitals sharing a cost-report home office fall in the same AHRQ system.
    """
    by_sys, own, level = collections.defaultdict(list), {}, collections.defaultdict(list)
    for h in hs:
        if h["gap_pct"] is None:
            continue
        a = ahrq.get(h["ccn"])
        level[a[1] if a and a[1] else "No AHRQ system"].append(h["gap_pct"])
        if a:
            by_sys[a[0]].append(h["gap_pct"])
            own[a[0]] = a[1]
    homes = collections.defaultdict(list)
    for h in hs:
        if h["sys"]:
            homes[h["sys"]].append(ahrq.get(h["ccn"], (None, None))[0])
    in_home = sum(len(v) for v in homes.values())
    agree = sum(collections.Counter(x for x in v if x).most_common(1)[0][1] for v in homes.values() if any(v))
    return {
        "level": {k: {"hospitals": len(v), "median_gap": round(float(np.median(v)), 4)} for k, v in sorted(level.items())},
        "spread_all": spread_test(list(by_sys.values())),
        "spread_by_type": {o: spread_test([g for s, g in by_sys.items() if own.get(s) == o])
                           for o in ("Nonprofit", "Catholic nonprofit", "Public", "Investor-owned")},
        "home_office_hospitals": in_home, "home_office_agree": agree,
        "ahrq_system_no_home_office": sum(1 for h in hs if not h["sys"] and h["ccn"] in ahrq),
    }


def linen_facts(con):
    """In-house against outsourced laundry, latest year with both worksheets loaded.

    In-house: Worksheet A line 8 salaries are a quarter or more of direct linen cost;
    outsourced: no linen salaries. Cost is after overhead allocation (Worksheet B Part I,
    line 8, column 8), so an in-house plant carries its capital and benefits, per
    adjusted patient day. Metro spread: CBSAs with 5+ hospitals, (p75 - p25) / median
    against random regroupings. Same method as probes/linen_probe.py.
    """
    year = con.sql("select max(file_year) from stg_hcris_nmrc where wksht_cd = 'B000001'").fetchall()[0][0]
    rows = con.sql(f"""
        with r as (select rpt_rec_num, ccn from stg_hcris_rpt where file_year = {year}),
        a as (select rpt_rec_num,
                     sum(value) filter (where clmn_num = '00100') as sal,
                     sum(value) filter (where clmn_num = '00200') as oth
              from stg_hcris_nmrc where wksht_cd = 'A000000' and line_num like '008%' and file_year = {year} group by 1),
        b as (select rpt_rec_num, sum(value) as cost from stg_hcris_nmrc
              where wksht_cd = 'B000001' and line_num = '00800' and clmn_num = '00800' and file_year = {year} group by 1)
        select coalesce(a.sal, 0), coalesce(a.oth, 0), b.cost, s.adjusted_patient_days, f.cbsa, f.beds
        from a join b using (rpt_rec_num) join r using (rpt_rec_num)
        join fct_hospital_year f on f.ccn = r.ccn and f.file_year = {year} and not f.is_partial_year and f.facility_type = 'STH'
        join fct_supply_spend s using (hospital_year_id)
        where b.cost > 0 and s.adjusted_patient_days > 0""").fetchall()
    unit = [(sal, oth, cost / apd, cbsa, beds or 0) for sal, oth, cost, apd, cbsa, beds in rows]
    inh = [u for u in unit if u[0] > 0.25 * (u[0] + u[1])]
    out = [u for u in unit if u[0] == 0]
    med = lambda xs: round(float(np.median(xs)), 2) if xs else None
    bands = []
    for lo, hi, label in ((0, 150, "under 150 beds"), (150, 100000, "150 beds or more")):
        a = [u[2] for u in inh if lo <= u[4] < hi]
        b = [u[2] for u in out if lo <= u[4] < hi]
        bands.append({"beds": label, "in_house": med(a), "outsourced": med(b), "n_in_house": len(a), "n_outsourced": len(b)})
    metros = collections.defaultdict(list)
    for u in unit:
        if u[3]:
            metros[u[3]].append(np.log(u[2]))
    rel = lambda v: float(np.subtract(*np.quantile(np.exp(v), [0.75, 0.25])) / np.median(np.exp(v)))
    groups = [np.array(g) for g in metros.values() if len(g) >= 5]
    real = float(np.median([rel(g) for g in groups]))
    pool = np.concatenate(groups); sizes = [len(g) for g in groups]
    rng = np.random.default_rng(0); sims = []
    for _ in range(NULL_DRAWS):
        p = rng.permutation(pool); k, ss = 0, []
        for s in sizes:
            ss.append(rel(p[k:k + s])); k += s
        sims.append(np.median(ss))
    return {"year": int(year), "in_house": {"hospitals": len(inh), "median": med([u[2] for u in inh])},
            "outsourced": {"hospitals": len(out), "median": med([u[2] for u in out])}, "by_beds": bands,
            "metros": {"metros": len(groups), "real": round(real, 3), "random": round(float(np.median(sims)), 3),
                       "share_random_as_tight": round(float(np.mean(np.array(sims) <= real)), 3)}}


SERVICES = {"06": "Maintenance and repairs", "07": "Plant operations and utilities", "08": "Laundry and linen", "09": "Housekeeping", "10": "Dietary"}
LABOR_SHARE = 0.68   # share of a support service's cost adjusted by the wage index
BED_BANDS = ((0, 100, "under 100 beds"), (100, 250, "100 to 249 beds"), (250, 100000, "250 beds or more"))


def _service_rows(con, line, year):
    """Per general acute hospital: salaries and other direct cost (Worksheet A), cost after
    overhead allocation (Worksheet B Part I), adjusted patient days, beds."""
    return con.sql(f"""
        with r as (select rpt_rec_num, ccn from stg_hcris_rpt where file_year = {year}),
        a as (select rpt_rec_num, sum(value) filter (where clmn_num = '00100') as sal, sum(value) filter (where clmn_num = '00200') as oth
              from stg_hcris_nmrc where wksht_cd = 'A000000' and line_num like '0{line}%' and file_year = {year} group by 1),
        b as (select rpt_rec_num, sum(value) as cost from stg_hcris_nmrc
              where wksht_cd = 'B000001' and line_num = '0{line}00' and clmn_num = '0{line}00' and file_year = {year} group by 1)
        select r.ccn, coalesce(a.sal, 0), coalesce(a.oth, 0), b.cost, s.adjusted_patient_days, coalesce(f.beds, 0)
        from a join b using (rpt_rec_num) join r using (rpt_rec_num)
        join fct_hospital_year f on f.ccn = r.ccn and f.file_year = {year} and not f.is_partial_year and f.facility_type = 'STH'
        join fct_supply_spend s using (hospital_year_id)
        where b.cost > 0 and s.adjusted_patient_days > 0 and coalesce(a.sal, 0) + coalesce(a.oth, 0) > 0""").fetchall()


# Intent: compare running a service in-house with contracting it out, at full cost. Direct cost alone
# would flatter in-house departments, whose buildings and benefits are booked elsewhere.
def services_facts(con):
    """Low-tech hospital services, in-house against contracted (probes/purchased_services_probe.py).

    In-house: Worksheet A salaries a quarter or more of the line's direct cost; contracted:
    salaries under 5%. Cost per adjusted patient day after overhead allocation (Worksheet B
    Part I), so in-house departments carry their buildings, equipment and benefits.
    Per hospital: each service's cost per adjusted patient day against the median of general
    acute hospitals in its bed band, adjusted for local wages (CMS FY2027 post-reclassification
    wage index from the OPPS impact file, applied to a 68% labor share), and the dollars above
    that median at its own volume. Plant operations is left out of the per-hospital comparison:
    after overhead allocation it carries building depreciation, which has nothing to do with
    whether the service is bought. Hospitals without a wage index are left out of it.
    Hospitals choose to contract for reasons this cannot see, so the comparison by mode is
    where to look, not a forecast of what switching would save.
    """
    year = con.sql("select max(file_year) from stg_hcris_nmrc where wksht_cd = 'B000001'").fetchall()[0][0]
    band = lambda beds: next(i for i, (lo, hi, _) in enumerate(BED_BANDS) if lo <= beds < hi)
    med = lambda xs: round(float(np.median(xs)), 2) if len(xs) else None
    out, per = [], collections.defaultdict(dict)
    wi = dict(con.sql("select ccn, wage_index from stg_opps_impact_2027 where wage_index > 0").fetchall())
    factor = lambda ccn: LABOR_SHARE * wi[ccn] + (1 - LABOR_SHARE)
    for line, name in SERVICES.items():
        R = _service_rows(con, line, year)
        share = lambda r: r[1] / (r[1] + r[2])
        unit = lambda r: r[3] / r[4]
        bands = []
        for i, (lo, hi, label) in enumerate(BED_BANDS):
            inb = [r for r in R if band(r[5]) == i]
            a = [unit(r) for r in inb if share(r) >= 0.25]
            b = [unit(r) for r in inb if share(r) < 0.05]
            bands.append({"beds": label, "in_house": med(a), "contracted": med(b), "n_in_house": len(a), "n_contracted": len(b),
                          "median_all": med([unit(r) for r in inb])})
        if line != "07":
            adj = [r for r in R if r[0] in wi]
            med_adj = [float(np.median([unit(r) / factor(r[0]) for r in adj if band(r[5]) == i] or [np.nan])) for i in range(len(BED_BANDS))]
            for r in adj:
                m = med_adj[band(r[5])] * factor(r[0])   # the band median, at this hospital's wages
                mode = "in-house" if share(r) >= 0.25 else "contracted" if share(r) < 0.05 else "mixed"
                per[r[0]][line] = [round(unit(r), 2), round(m, 2), int(max(0.0, (unit(r) - m) * r[4])), mode]
        trend = []
        for y in range(2012, year + 1):
            Ry = _service_rows(con, line, y)
            if Ry:
                trend.append([y, round(float(np.mean([share(r) < 0.05 for r in Ry])), 3)])
        out.append({"line": line, "name": name, "hospitals": len(R), "bands": bands, "contracted_share": trend,
                    "above_median_total": int(sum(v[line][2] for v in per.values() if line in v)) if line != "07" else None})
    return {"year": int(year), "services": out}, per


def inventory_facts(hs, by_type):
    """Days of supplies and drugs on hand, measured on peer-level spend.

    invd = inventory / (own supplies and drugs spend / (1 + combined gap) / days in
    period): stock against what comparable hospitals would spend in a day. Measured
    on a hospital's own spend instead, days fall mechanically as spend rises, which
    hides the relation. Quartiles are of the combined gap against peers.
    """
    pts = [(h["gap_pct"], h["invd"]) for h in hs if h["gap_pct"] is not None and h["invd"] is not None]
    g = np.array([p[0] for p in pts]); d = np.array([p[1] for p in pts])
    rank = lambda v: np.argsort(np.argsort(v))
    q = np.quantile(g, [0.25, 0.5, 0.75])
    band = np.searchsorted(q, g)
    return {"hospitals": len(pts), "rank_corr": round(float(np.corrcoef(rank(g), rank(d))[0, 1]), 3),
            "median_days_by_gap_quarter": [round(float(np.median(d[band == b])), 1) for b in range(4)],
            "near_peers_median_days": round(float(np.median(d[np.abs(g) <= 0.05])), 1),
            "cash": inventory_cash(hs),
            "by_type": by_type}


MAX_INV_DAYS = 365   # a year or more of stock is usually a filing or entity-boundary problem


# Intent: put a dollar figure on stock beyond what a typical hospital keeps. Independent hospitals are
# reported apart, because a system may hold stock somewhere its hospitals' reports don't show.
def inventory_cash(hs):
    """Cash held in stock beyond what the median hospital keeps.

    Days here are of the hospital's own supplies and drugs spend (invd / (1 + gap)),
    so a hospital that spends above its peers is not counted twice. Reference: the
    median of those days across measured general acute hospitals. Stock above it, in
    dollars: inv * (1 - ref / days).

    Independent means no home office on the cost report and no AHRQ system: neither
    a parent that may hold stock in a central warehouse nor one that books payables
    for its hospitals. Most hospitals filing without a home office still belong to an
    AHRQ system, so those are counted with system hospitals, as less certain.
    Payables days (accounts payable over operating expense per day) are compared
    for independent hospitals only, by quarter of days on hand.
    """
    m = []
    for h in hs:
        if h["invd"] is None or not h["inv"] or h["gap_pct"] is None:
            continue
        days = h["invd"] / (1 + h["gap_pct"])
        if 0 < days <= MAX_INV_DAYS:
            m.append((h, days))
    ref = float(np.median([d for _, d in m]))
    above = lambda h, d: h["inv"] * max(0.0, 1 - ref / d)
    ind = [(h, d) for h, d in m if not h["sys"] and not h["own"]]
    rest = [(h, d) for h, d in m if h["sys"] or h["own"]]
    q = np.quantile([d for _, d in ind], [0.25, 0.75])
    ap = lambda xs: int(np.median([h["apd"] for h, _ in xs if h["apd"] is not None]))
    top = sorted(m, key=lambda x: -above(*x))[:10]
    return {"reference_days": round(ref, 1), "hospitals": len(m), "max_days": MAX_INV_DAYS,
            "left_off": sum(1 for h in hs if h["invd"] is not None and h["gap_pct"] is not None and h["invd"] / (1 + h["gap_pct"]) > MAX_INV_DAYS),
            "all": {"above": sum(1 for h, d in m if d > ref), "dollars": int(sum(above(h, d) for h, d in m)),
                    "top10_share": round(sum(sorted((above(h, d) for h, d in m), reverse=True)[:10]) / sum(above(h, d) for h, d in m), 3),
                    "inventory": int(sum(h["inv"] for h, _ in m))},
            "independent": {"hospitals": len(ind), "above": sum(1 for h, d in ind if d > ref),
                            "dollars": int(sum(above(h, d) for h, d in ind)),
                            "inventory": int(sum(h["inv"] for h, _ in ind)),
                            "median_above": int(np.median([above(h, d) for h, d in ind if d > ref])),
                            "payables_days_most_stock": ap([x for x in ind if x[1] >= q[1]]),
                            "payables_days_least_stock": ap([x for x in ind if x[1] <= q[0]]),
                            "quarter_n": [sum(1 for x in ind if x[1] >= q[1] and x[0]["apd"] is not None), sum(1 for x in ind if x[1] <= q[0] and x[0]["apd"] is not None)]},
            "in_system": {"hospitals": len(rest), "dollars": int(sum(above(h, d) for h, d in rest)),
                          "no_home_office": sum(1 for h, _ in rest if not h["sys"])},
            "top": [{"ccn": h["ccn"], "name": h["name"], "state": h["state"], "days": round(d, 1), "inv": h["inv"],
                     "above": int(above(h, d)), "gap_pct": h["gap_pct"], "system": h["sys_name"] if h["sys"] else None, "ahrq": bool(h["own"])}
                    for h, d in top]}


def below_gap_facts(hs, a):
    bg = [h for h in hs if verdict(h, a)[0] == "below_gap"]
    still = [h for h in bg if h["ot"] is not None and h["oi"] + h["ot"] < 0]
    return {"n": len(bg), "below_zero_with_other_income": len(still),
            "supply_excess": int(sum(h["sx"] or 0 for h in bg))}


# CY2027 OPPS final rule (CMS-1850-FC, published 6 Nov 2026).
OPPS_UPDATE_2027 = 0.023   # annual payment update in the rule; left out so the stress test holds revenue as filed


# Use the government's own hospital-by-hospital estimate where one exists. Building one from cost
# reports was possible, and serves as the cross-check instead.
def opps_340b_rule(con):
    """Net dollars a year each hospital loses (+) or gains (-) under Medicare's CY2027
    outpatient rule, from CMS's own hospital-level impact file (stg_opps_impact_2027).

    o340 = -(estimated 2027 payment - estimated 2026 payment * (1 + 0.023))

    That is the change beyond the 2.3% annual update: the 340B drug rate (ASP minus
    28% instead of plus 6%), the 7.5% budget-neutral increase to non-drug payments,
    the 2% remedy offset for hospitals in Medicare before 2018, and the smaller
    changes in the same rule (site-neutral imaging, wage index, outliers), which the
    file does not separate. Traditional Medicare, program and beneficiary payments.
    Hospitals not in CMS's file (children's, cancer, a few others) get null.
    a340 marks 340B hospitals the drug cut applies to: in 340B and not a rural sole
    community or essential access hospital in CMS's file.
    probes/opps_340b_probe.py checks these figures against an independent estimate
    from cost report Worksheet D Part V and E Part B.
    """
    rows = con.sql("""
        select q.ccn, q.participates_340b, i.rural_sch_or_eah, i.opps_payment_2026, i.opps_payment_2027
        from fct_hospital_squeeze q
        left join stg_opps_impact_2027 i on i.ccn = q.ccn
        where q.is_current""").fetchall()
    # A hospital missing from the government's file stays missing, never zero, so "no estimate" can't be
    # read as "no effect".
    o340, aff = {}, {}
    for ccn, b340, rsch, p26, p27 in rows:
        if p26 is None or p27 is None or p26 <= 0:
            continue
        o340[ccn] = int(round(-(p27 - p26 * (1 + OPPS_UPDATE_2027))))
        aff[ccn] = bool(b340) and not rsch
    facts = {"source": "CMS CY2027 OPPS final rule facility-specific impact file (CMS-1850-FC)",
             "update_left_out": OPPS_UPDATE_2027, "hospitals": len(o340)}
    return o340, aff, facts


def rule_340b_facts(hs, a, rule):
    """What the CY2027 outpatient rule does across the set, at the other defaults."""
    on, off = dict(a, opps_340b=1.0), dict(a, opps_340b=0.0)
    h0, h1 = headline(hs, off), headline(hs, on)
    m = [h for h in hs if h.get("o340") is not None]
    b = [h for h in m if h["b340"]]
    aff = [h for h in b if h.get("a340")]
    oth = [h for h in m if not h["b340"]]
    pts = lambda h: h["o340"] / h["npr"] if h["npr"] else None
    return {**rule,
            "in_340b": len(b), "in_340b_losing": sum(1 for h in b if h["o340"] > 0),
            "in_340b_net": int(sum(h["o340"] for h in b)),
            "affected": len(aff), "affected_losing": sum(1 for h in aff if h["o340"] > 0),
            "affected_net": int(sum(h["o340"] for h in aff)),
            "affected_median": int(np.median([h["o340"] for h in aff])),
            "others": len(oth), "others_gaining": sum(1 for h in oth if h["o340"] < 0),
            "others_net": int(sum(h["o340"] for h in oth)),
            "missing": sum(1 for h in hs if h.get("o340") is None),
            "turn_negative_off": h0["turn_negative"], "turn_negative_on": h1["turn_negative"],

            "total_net": int(sum(h["o340"] for h in m)),
            "affected_median_points": round(float(np.median([pts(h) for h in aff if pts(h) is not None])), 5),
            # ranked by share of net patient revenue, among hospitals losing $1M or more, so the
            # table shows who is hit hardest rather than who is largest
            "largest_losses": [{"ccn": h["ccn"], "name": h["name"], "state": h["state"], "o340": h["o340"],
                                "points": round(pts(h), 4) if pts(h) is not None else None}
                               for h in sorted((h for h in m if h["o340"] >= 1e6 and pts(h) is not None),
                                               key=lambda h: -pts(h))[:10]]}


def main():
    con = duckdb.connect(str(WAREHOUSE), read_only=True)
    B, R, _ = bm.compute(con, types=("STH",))
    cols = ["ccn", "file_year", "hospital_name", "city", "state", "rural_urban", "beds", "home_office_number",
            "home_office_name", "case_mix_index", "net_patient_revenue", "operating_income", "other_income", "supplies_implants_cost",
            "drugs_cost", "medicaid_net_revenue", "medicaid_implausible", "dsh_percentage", "likely_340b_eligible",
            "participates_340b", "entity_type_340b", "contract_pharmacies_340b", "participating_since_340b",
            "contract_pharmacies_pbm_share",
            "fy_end_date"]
    mart = [dict(zip(cols, r)) for r in con.sql(
        f"select {', '.join(cols)} from fct_hospital_squeeze where is_current order by ccn").fetchall()]
    # Movable equipment, general acute hospitals, full-year reports (Worksheet A-7 and A).
    # Age = accumulated depreciation / annual depreciation, the usual "average age" proxy.
    # Accumulated depreciation is filed as a negative (contra-asset) amount, hence abs().
    # Purchases above 3 times the opening equipment balance, or over $50M with no opening balance, are
    # filing errors (St. Cloud reported $2.99B on a $0.41B base in 2024) and are left out of the total.
    equipment = [{"year": int(y), "hospitals": int(n), "purchases": float(pu), "trimmed": int(tr), "lease": float(le),
                  "lease_share_opex": round(float(lo), 5), "reinvestment": round(float(ri), 4), "age_years": round(float(ag), 2)}
                 for y, n, pu, tr, le, lo, ri, ag in con.sql("""
        select file_year, count(*),
               coalesce(sum(movable_equip_purchases) filter (where not coalesce((movable_equip_begin > 0 and movable_equip_purchases > 3 * movable_equip_begin) or (coalesce(movable_equip_begin, 0) <= 0 and movable_equip_purchases > 5e7), false)), 0),
               count(*) filter (where coalesce((movable_equip_begin > 0 and movable_equip_purchases > 3 * movable_equip_begin) or (coalesce(movable_equip_begin, 0) <= 0 and movable_equip_purchases > 5e7), false)),
               coalesce(sum(movable_equip_lease_cost), 0),
               coalesce(median(movable_equip_lease_cost / nullif(operating_expense, 0)), 0),
               median(movable_equip_purchases / nullif(movable_equip_begin, 0)),
               median(abs(movable_equip_accum_depreciation) / movable_equip_depreciation)
                   filter (where movable_equip_accum_depreciation <> 0 and movable_equip_depreciation > 0)
        from fct_hospital_year
        where facility_type = 'STH' and not is_partial_year and file_year between 2012 and 2024
        group by 1 order by 1""").fetchall()]
    # Inventory (Worksheet G) for each current report, and days on hand by type and year.
    inventory = {c: (float(i), int(pd), None if ap is None or not ox else float(ap) / float(ox) * int(pd))
                 for c, i, pd, ap, ox in con.sql("""
        select q.ccn, f.inventory, f.period_days, f.accounts_payable, nullif(f.operating_expense, 0)
        from fct_hospital_squeeze q
        join fct_hospital_year f on f.ccn = q.ccn and f.file_year = q.file_year and not f.is_partial_year
        where q.is_current and f.inventory > 0""").fetchall()}
    inv_by_type = [{"type": t, "year": int(y), "hospitals": int(n), "median_days": round(float(m), 1)} for t, y, n, m in con.sql("""
        select f.facility_type, f.file_year, count(*),
               median(f.inventory / ((s.supplies_implants_cost + s.drugs_cost) / f.period_days))
        from fct_hospital_year f join fct_supply_spend s using (hospital_year_id)
        where not f.is_partial_year and f.facility_type in ('STH', 'CAH') and f.file_year between 2018 and 2024
          and f.inventory > 0 and s.supplies_implants_cost + s.drugs_cost > 0
        group by 1, 2 order by 1, 2""").fetchall()]
    cash = {c: float(v) for c, v in con.sql("""
        select q.ccn, (coalesce(f.cash, 0) + coalesce(f.temporary_investments, 0)) / (f.operating_expense / f.period_days)
        from fct_hospital_squeeze q
        join fct_hospital_year f on f.ccn = q.ccn and f.file_year = q.file_year and not f.is_partial_year
        where q.is_current and f.operating_expense > 0 and f.cash is not null""").fetchall()}
    pharm = [{"parent": p, "owner_type": o, "arrangements": int(n)} for p, o, n in con.sql(
        "select parent, owner_type, count(*) from stg_340b_contract_pharmacy group by 1, 2 order by 3 desc, 1").fetchall()]
    ahrq = {c: (s, o) for c, s, o in con.sql(
        "select ccn, ahrq_system_id, ahrq_system_ownership from stg_ahrq_hospital where ahrq_system_id is not null").fetchall()}
    ahrq_names = {s: [n, o] for s, n, o in con.sql(
        "select distinct ahrq_system_id, ahrq_system_name, ahrq_system_ownership from stg_ahrq_hospital where ahrq_system_id is not null").fetchall()}
    linen = linen_facts(con)
    services, per_service = services_facts(con)
    o340, aff340, rule340 = opps_340b_rule(con)
    con.close()

    # net combined supply+drug gap per benchmark row, as in probes/persona_probe.py
    n = len(B["ccn"])
    both = np.ones(n, dtype=bool)
    own = np.zeros(n)
    peer = np.zeros(n)
    cat_g, cat_peer = {}, {}
    for k in ("supplies", "drugs"):
        cat = bm.CATEGORIES[k]
        pm = R[MODE][k]["peer_med"]
        g = B["unit_" + k] / pm - 1
        ok = B["ok_" + k] & np.isfinite(g) & (g >= bm.EXTREME_LOW) & (g <= bm.EXTREME_HIGH)
        both &= ok
        own += np.where(ok, B["unit_" + k] * B[cat["denom"]], 0)
        peer += np.where(ok, pm * B[cat["denom"]], 0)
        cat_g[k] = g
        cat_peer[k] = pm * B[cat["denom"]]
    gap_p = np.where(both, own / np.where(peer > 0, peer, np.nan) - 1, np.nan)
    pos = {(c, int(y)): i for i, (c, y) in enumerate(zip(B["ccn"], B["year"]))}

    with open(REPO / "dbt" / "seeds" / "medicaid_cut_by_state.csv", encoding="utf-8") as f:
        mfac = {r["state"]: float(r["factor"]) for r in csv.DictReader(f)}
    bench = json.loads((REPO / "site" / "data" / "benchmark.json").read_text(encoding="utf-8"))["by_ccn"]
    rows = []
    for h in mart:
        i = pos.get((h["ccn"], int(h["file_year"])))
        gp_pct = gap_p[i] if i is not None else np.nan
        peer_spend = peer[i] if i is not None and np.isfinite(gp_pct) else np.nan
        m = None if h["medicaid_implausible"] else dollars(h["medicaid_net_revenue"])
        has = i is not None and np.isfinite(gp_pct)
        sp = cat_g["supplies"][i] if has else np.nan
        dp = cat_g["drugs"][i] if has else np.nan
        sg = dollars(sp * cat_peer["supplies"][i]) if has else None
        dg = dollars(dp * cat_peer["drugs"][i]) if has else None
        rows.append({
            "ccn": h["ccn"], "name": h["hospital_name"], "city": h["city"], "state": h["state"],
            "rural": h["rural_urban"] == "R", "beds": dollars(h["beds"]), "cmi": pct(h["case_mix_index"], 3),
            "sys": h["home_office_number"], "sys_name": h["home_office_name"],
            "npr": dollars(h["net_patient_revenue"]), "oi": dollars(h["operating_income"]),
            "s": dollars(h["supplies_implants_cost"]), "d": dollars(h["drugs_cost"]), "m": m,
            "b340": bool(h["participates_340b"]), "b340t": h["entity_type_340b"],
            "cp": None if h["contract_pharmacies_340b"] is None else int(h["contract_pharmacies_340b"]),
            "cpp": pct(h["contract_pharmacies_pbm_share"], 3) if h["contract_pharmacies_pbm_share"] is not None else None,
            "own": ahrq[h["ccn"]][1] if h["ccn"] in ahrq else None,
            "invd": (round(inventory[h["ccn"]][0] / ((dollars(h["supplies_implants_cost"]) + dollars(h["drugs_cost"])) / (1 + gp_pct) / inventory[h["ccn"]][1]), 1)
                     if h["ccn"] in inventory and np.isfinite(gp_pct) and h["supplies_implants_cost"] and h["drugs_cost"] else None),
            "inv": int(inventory[h["ccn"]][0]) if h["ccn"] in inventory else None,
            "apd": (round(inventory[h["ccn"]][2]) if h["ccn"] in inventory and inventory[h["ccn"]][2] is not None
                    and 0 <= inventory[h["ccn"]][2] < 1000 else None),
            "b340y": h["participating_since_340b"].year if h["participating_since_340b"] else None, "gap_pct": pct(gp_pct),
            "_peer_spend": peer_spend, "_gap_signed": dollars(gp_pct * peer_spend) if np.isfinite(gp_pct) else None,
            "gp": max(0, dollars(gp_pct * peer_spend)) if np.isfinite(gp_pct) else None,
            "gs": None, "sister": None, "year": int(h["file_year"]),
            "sp": pct(sp), "dp": pct(dp), "sg": sg, "dg": dg,
            "mixed": bool(has and sp * dp < 0 and abs(sp) >= ABOVE and abs(dp) >= ABOVE),
            "ot": dollars(h["other_income"]),
            # a system hospital's cash often sits with its parent, so days of cash only outside systems
            "dc": round(cash[h["ccn"]]) if h["ccn"] in cash and 0 <= cash[h["ccn"]] < 5000 and not h["home_office_number"] else None,
            "sf": bool(bench.get(h["ccn"], {}).get("sf")), "df": bool(bench.get(h["ccn"], {}).get("df")),
            "sx": bench.get(h["ccn"], {}).get("sx"), "bm": h["ccn"] in bench, "mf": mfac.get(h["state"], 1.0), "asys": ahrq[h["ccn"]][0] if h["ccn"] in ahrq else None,
            "o340": o340.get(h["ccn"]), "a340": aff340.get(h["ccn"]),
        })

    # within-system: each hospital against its own system's best-quartile gap
    by_sys = collections.defaultdict(list)
    for r in rows:
        if r["sys"] and r["gap_pct"] is not None:
            by_sys[r["sys"]].append(r)
    # A system's own best-quartile hospital is the comparison here. It answers a different question from
    # peers: what is already being done somewhere in the same organization.
    systems = []
    for num, members in by_sys.items():
        if len(members) < MIN_SYSTEM:
            continue
        g = np.array([r["gap_pct"] for r in members])
        q25, q75 = np.quantile(g, 0.25), np.quantile(g, 0.75)
        bench = min(members, key=lambda r: (abs(r["gap_pct"] - q25), r["ccn"]))
        total = 0
        for r in members:
            r["gs"] = max(0, dollars((r["gap_pct"] - q25) * r["_peer_spend"]))
            total += r["gs"]
            if r is not bench:
                r["sister"] = {"ccn": bench["ccn"], "name": bench["name"], "gap_pct": bench["gap_pct"]}
        all_members = sorted((r for r in rows if r["sys"] == num), key=lambda r: r["ccn"])
        systems.append({
            "num": num, "name": members[0]["sys_name"], "n_hospitals": len(all_members), "n_benchmarked": len(members),
            "q25": pct(q25), "q75": pct(q75), "spread": pct(q75 - q25), "standardization": total,
            "per_hospital": int(round(total / len(members))),
            "benchmark": {"ccn": bench["ccn"], "name": bench["name"], "gap_pct": bench["gap_pct"]},
            # is the opportunity one hospital or the whole system?
            "top_share": round(max(r["gs"] for r in members) / total, 3) if total > 0 else None,
            "one_hospital": bool(total > 0 and max(r["gs"] for r in members) >= 0.5 * total),
            "furthest": (lambda w: {"ccn": w["ccn"], "name": w["name"], "gap_pct": w["gap_pct"],
                                    "sp": w["sp"], "dp": w["dp"]})(max(members, key=lambda r: (r["gap_pct"], r["ccn"]))),
            "peer_gap_above": sum(r["gp"] for r in members),
            "hospitals": [r["ccn"] for r in all_members],
        })
    systems.sort(key=lambda s: (-s["standardization"], s["num"]))

    for r in rows:
        r.pop("_peer_spend")
        r.pop("_gap_signed")
    cols_out = ["ccn", "name", "city", "state", "rural", "beds", "cmi", "sys", "sys_name", "npr", "oi", "s", "d", "m",
                "b340", "b340t", "cp", "cpp", "b340y", "invd", "inv", "apd", "own", "gap_pct", "gp", "gs", "sister", "year", "sp", "dp", "sg", "dg", "mixed", "ot", "dc", "sf", "df", "sx", "bm", "mf", "asys", "o340", "a340"]
    table = {"columns": cols_out, "rows": [[r[c] for c in cols_out] for r in rows]}

    A = assumptions()
    a = {r["key"]: r["default"] for r in A}
    # re-derive everything from the file as written, so the site reproduces it exactly
    sizes = {"hospitals.json": write(OUT / "hospitals.json", table)}
    back = json.loads((OUT / "hospitals.json").read_text(encoding="utf-8"))
    hs = [dict(zip(back["columns"], v)) for v in back["rows"]]
    head = headline(hs, a)
    # The supply lines hold a median 52% of booking-proof clinical non-salary cost
    # (probes/normalization_probe.py), so the supply shock may be understated: the same
    # count with supply spend scaled up to that base bounds the range.
    head_hi = headline([dict(h, s=None if h["s"] is None else h["s"] / SUPPLY_CAPTURE) for h in hs], a)

    # sensitivity: price shock alone (supplies and drugs together), 0..20%
    # Move one assumption across its range. A single scenario would hide how much the answer depends on
    # the price increase chosen.
    curve = []
    for step in range(0, 21):
        x = step / 100
        aa = dict(a, supply_price=x, drug_price=x, tariff_supply=0.0)
        hh = headline(hs, aa)
        curve.append({"price": x, "turn_negative": hh["turn_negative"]})

    complete = [h for h in hs if verdict(h, a)[0] != "incomplete"]
    shocks = [verdict(h, a)[1] for h in complete]
    pts = [100 * s / h["npr"] for s, h in zip(shocks, complete)]
    # Everything the pages quote is computed here and written once, so no page carries its own copy of a
    # number.
    summary = {
        "data_year": max(h["year"] for h in hs),
        "assumptions": A,
        "defaults": a,
        "headline": head,
        "supply_capture": SUPPLY_CAPTURE,
        # AHRQ Compendium of U.S. Health Systems (2023): system id -> [name, ownership], for the operator view
        "ahrq_systems": {s: v for s, v in sorted(ahrq_names.items()) if any(h["asys"] == s for h in hs)},
        "headline_full_supply": {k: head_hi[k] for k in ("turn_negative", "turn_negative_flagged", "thin_cash")},
        "curve": curve,
        "coverage": {
            "hospitals": len(hs),
            "complete": len(complete),
            "missing_medicaid": sum(1 for h in hs if h["m"] is None),
            "peer_gap_measured": sum(1 for h in hs if h["gp"] is not None),
            "in_system_benchmark": sum(1 for h in hs if h["gs"] is not None),
            "participates_340b": sum(1 for h in hs if h["b340"]),
        },
        "shock_default": {
            "total": int(sum(shocks)),
            "median_margin_points": round(float(np.median(pts)), 2),
            "p90_margin_points": round(float(np.percentile(pts, 90)), 2),
        },
        "systems": {
            "n": len(systems),
            "hospitals": sum(s["n_benchmarked"] for s in systems),
            "standardization_total": int(sum(s["standardization"] for s in systems)),
            "median_spread": round(float(np.median([s["q75"] - s["q25"] for s in systems])), 4),
            "top": [{"num": s["num"], "name": s["name"], "standardization": s["standardization"]} for s in systems[:5]],
        },
        "system_test": system_test(systems, hs),
        "below_gap": below_gap_facts(hs, a),
        "contract_pharmacy_owners": pharm,
        "equipment": equipment,
        "inventory": inventory_facts(hs, inv_by_type),
        "ownership": ownership_facts(hs, ahrq),
        "linen": linen,
        "services": services,
        "rule_340b": rule_340b_facts(hs, a, rule340),
        "peer_gap_total_above": int(sum(h["gp"] for h in hs if h["gp"] is not None)),
    }
    sizes["systems.json"] = write(OUT / "systems.json", systems)
    # Per hospital, per service: [cost per adjusted patient day, band median, dollars above, mode]
    sizes["services.json"] = write(OUT / "services.json", {c: v for c, v in per_service.items() if c in {h["ccn"] for h in hs}})
    sizes["summary.json"] = write(OUT / "summary.json", summary)
    print(json.dumps({k: summary[k] for k in ("data_year", "headline", "coverage", "shock_default", "systems",
                                               "peer_gap_total_above")}, indent=1))
    print({k: f"{v / 1024:.0f} KB" for k, v in sizes.items()})


if __name__ == "__main__":
    main()
