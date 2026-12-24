"""Supply spend benchmarking: peers, dollar gaps, trajectories and turnarounds.

Method
  Peers      For each hospital and year, the 25 nearest hospitals of the same
             type and year on structure: beds, teaching intensity, outpatient
             share, Medicaid share, rural or urban. In "case mix" mode the
             estimated case mix index is added. Peers are never matched on the
             spending being compared, so the comparison is not circular.
  Unit cost  Category spend per unit of activity (see CATEGORIES).
  Gap        (hospital unit cost - peers' median unit cost) x hospital volume,
             in dollars. Positive means it spends more than peers.
  Trajectory Gap as a share of the peer median now, against three years
             earlier.
  Turnaround A past hospital-year that was 15% or more above its peers in a
             category; it "closed the gap" if three years later it was within
             5% of its peers or below them.

Drug peers are also drawn only from hospitals in the same census region, with the
same transplant status (any transplant program that year or none) and the same
340B status that year (HRSA registration spells, stg_340b_spell). Where that
group has fewer than MIN_STRATUM hospitals in a year, region is dropped. Among
nonprofit and government hospitals of the same size, 340B participants ran 11 to
20 points higher on drugs against peers than non-participants (2024), with no
such pattern on supplies. Tested in
probes/peer_quality_probe.py: transplant hospitals ran a median +17% on drugs
against -1% for others, and 12.6% of drug gap variance lay between states against
2.4% by chance. Supplies are matched on structure alone (the matching features
explain under 1% of the remaining supply gap variance).

In case-mix mode, peers for supplies are also matched on specialty programs that
raise supply spend (open heart surgery, burn unit, shock trauma, transplant center,
implant-heavy share of Medicare discharges), and peers for drugs on programs that
raise drug spend (chemotherapy, burn unit, oncology share of Medicare discharges,
radiation therapy share of cost). From dbt int_program_mix; tested in
probes/program_probe.py.

Values outside each year's 1st to 99th percentile are not used, either as a
peer or for a gap. Everything is as filed.
"""
import collections
import datetime

import numpy as np
from sklearn.neighbors import NearestNeighbors

K_PEERS = 25
POOL = 80                      # nearest candidates searched before filtering for valid values
ABOVE, CLOSED = 0.15, 0.05
# A gap beyond these bounds usually means the cost is booked on another line
# or in another entity. Such gaps are shown with a warning and left out of totals.
EXTREME_LOW, EXTREME_HIGH = -0.6, 1.5
HORIZON = 3
MIN_STRATUM = 30

# Each category names its cost, the volume it is divided by, and which direction is unfavorable. Volume
# differs on purpose: linen follows patient days, supplies follow discharges. One shared denominator
# would make some hospitals look costly only because their patients stay longer.
CATEGORIES = {
    "supplies": dict(label="Supplies and implants", cost="supplies_implants_cost", denom="adjusted_discharges",
                     unit="per adjusted discharge", direction="lower",
                     program=["p_open_heart", "p_burn", "p_trauma", "p_transplant_center", "implant_share"],
                     note="Central supply, medical supplies and implantable devices. Worksheet A lines 14, 71 and 72, column 7. Peers are also matched on open heart surgery, burn and trauma units, transplant activity and implant-heavy surgery."),
    "drugs": dict(label="Drugs and pharmacy", cost="drugs_cost", denom="adjusted_discharges",
                  unit="per adjusted discharge", direction="lower", stratify=True,
                  program=["p_chemo", "p_burn", "onc_share", "rad_share"],
                  note="Pharmacy and drugs charged to patients. Worksheet A lines 15 and 73, column 7. Peers also share the census region, transplant and 340B status, and are matched on chemotherapy, burn units, cancer discharges and radiation therapy. Outpatient infusion volume is not published per hospital, so a large infusion business can still lift it."),
    "linen": dict(label="Laundry and linen", cost="linen_cost", denom="adjusted_patient_days",
                  unit="per adjusted patient day", direction="lower",
                  note="Worksheet A line 8, column 7. About a third of the variation is between health systems."),
    "blood": dict(label="Blood", cost="blood_cost", denom="adjusted_discharges",
                  unit="per adjusted discharge", direction="lower",
                  note="Whole blood, red cells, and blood storing and processing. Worksheet A lines 62 and 63. About half of general acute hospitals report it; a blank means it is booked elsewhere."),
    "equipment": dict(label="Equipment reinvestment", cost="equipment_purchases", denom="equipment_opening_balance",
                      unit="of opening equipment balance", direction="higher", rate=True, turnarounds=False,
                      note="Movable equipment bought in the year as a share of the opening balance. Worksheet A-7 Part I line 6. A gap below peers means equipment is ageing faster than at comparable hospitals."),
}
# Census regions, for drug peers.
REGION = {}
for _r, _states in (("northeast", "CT ME MA NH RI VT NJ NY PA"),
                    ("midwest", "IL IN MI OH WI IA KS MN MO NE ND SD"),
                    ("south", "DE DC FL GA MD NC SC VA WV AL KY MS TN AR LA OK TX PR VI"),
                    ("west", "AZ CO ID MT NV NM UT WY AK CA HI OR WA GU AS MP")):
    for _st in _states.split():
        REGION[_st] = _r

# What makes two hospitals comparable. Cost is left out of this list: matching on it would pick peers
# that already spend the same and hide the gap being measured.
STRUCT = ["log_beds", "residents_per_bed", "outpatient_share", "medicaid_day_share", "rural"]
MODES = {"cmi": STRUCT + ["log_cmi"], "basic": STRUCT}


def r4(v):
    if v is None or not np.isfinite(v):
        return None
    return float(f"{v:.4g}")


# One array per column, all in the same row order, so every later step can refer to a hospital-year by
# its row number.
def load(con):
    cols = ["ccn", "file_year", "facility_type", "is_partial_year", "beds", "residents_per_bed",
            "outpatient_share", "medicaid_day_share", "rural_urban", "case_mix_index",
            "adjusted_discharges", "adjusted_patient_days", "equipment_opening_balance", "net_patient_revenue", "state"]
    cols += sorted({c["cost"] for c in CATEGORIES.values()})
    rows = con.sql(f"select {', '.join(cols)} from fct_supply_spend order by ccn, file_year").fetchall()
    d = {c: np.array([r[i] for r in rows], dtype=object) for i, c in enumerate(cols)}
    f = lambda c: np.array([np.nan if v is None else float(v) for v in d[c]])
    out = {"ccn": d["ccn"].astype(str), "year": f("file_year").astype(int), "type": d["facility_type"].astype(str),
           "partial": np.array([bool(v) for v in d["is_partial_year"]])}
    tx = {(r[0], int(r[1])) for r in con.sql("select distinct ccn, file_year from fct_transplant_program_year").fetchall()}
    # in 340B on 1 July of the report year, from HRSA registration spells
    spells = collections.defaultdict(list)
    for c, s, e in con.sql("select ccn, start_date, end_date from stg_340b_spell").fetchall():
        spells[c].append((s, e))
    def in340b(c, y):
        mid = datetime.date(int(y), 7, 1)
        return any(s <= mid and (e is None or e > mid) for s, e in spells.get(c, ()))
    out["b340"] = np.array([in340b(c, y) for c, y in zip(out["ccn"], out["year"])])
    out["stratum"] = np.array([f"{REGION.get(st or '', 'other')}|{'tx' if (c, int(y)) in tx else 'no'}|{'340b' if b else 'no340b'}"
                               for c, y, st, b in zip(out["ccn"], out["year"], d["state"], out["b340"])])
    prog_cols = ["p_chemo", "p_burn", "p_open_heart", "p_trauma", "p_transplant_center", "onc_share", "implant_share", "rad_share"]
    pm = {(r[0], int(r[1])): r[2:] for r in con.sql(
        f"select ccn, file_year, {', '.join(prog_cols)} from int_program_mix").fetchall()}
    for j, pc in enumerate(prog_cols):
        out[pc] = np.array([float(pm[(c, int(y))][j] or 0) if (c, int(y)) in pm else 0.0
                            for c, y in zip(out["ccn"], out["year"])])
    out["log_beds"] = np.log(np.where(f("beds") > 0, f("beds"), np.nan))
    out["residents_per_bed"] = np.clip(f("residents_per_bed"), 0, 1.5)
    out["outpatient_share"] = f("outpatient_share")
    out["medicaid_day_share"] = f("medicaid_day_share")
    out["rural"] = np.array([1.0 if v == "R" else 0.0 if v == "U" else np.nan for v in d["rural_urban"]])
    out["log_cmi"] = np.log(np.where(f("case_mix_index") > 0, f("case_mix_index"), np.nan))
    out["cmi"] = f("case_mix_index")
    for c in ("adjusted_discharges", "adjusted_patient_days", "equipment_opening_balance", "net_patient_revenue"):
        out[c] = f(c)
    for k, c in CATEGORIES.items():
        cost, den = f(c["cost"]), out[c["denom"]]
        unit = np.where((cost > 0) & (den > 0), cost / den, np.nan)
        out["cost_" + k] = cost
        out["unit_" + k] = unit
    return out


# Trim within each year and hospital type. One cutoff for all years would mistake inflation for
# outliers.
def trim_by_year(D, types):
    """Mark unit costs outside each year's 1st-99th percentile as unusable."""
    for k in CATEGORIES:
        u = D["unit_" + k]
        ok = np.zeros(len(u), dtype=bool)
        for t in types:
            for y in np.unique(D["year"]):
                g = (D["type"] == t) & (D["year"] == y) & ~D["partial"] & np.isfinite(u)
                if g.sum() < 30:
                    continue
                lo, hi = np.percentile(u[g], [1, 99])
                ok |= g & (u >= lo) & (u <= hi)
        D["ok_" + k] = ok


# Scale by median and middle spread, because a few very large hospitals would otherwise set the scale
# for everyone.
def robust_scale(X):
    med = np.nanmedian(X, axis=0)
    q75, q25 = np.nanpercentile(X, [75, 25], axis=0)
    span = np.where(q75 > q25, q75 - q25, 1.0)
    return np.clip((X - med) / span, -3, 3)


# Intent: say what a hospital would spend if it were typical of hospitals like it. Method: find its
# nearest neighbors on structure, then take the median of their unit costs. A regression would give one
# national formula; neighbors give a list of named hospitals that a reader can check and argue with.
def compute(con, types=("STH", "CAH")):
    D = load(con)
    trim_by_year(D, types)
    n = len(D["ccn"])
    res = {m: {k: {"peer_med": np.full(n, np.nan), "peers": [None] * n} for k in CATEGORIES} for m in MODES}
    checks = {}
    for mode, feats in MODES.items():
        for t in types:
            if mode == "cmi" and t != "STH":
                continue
            for y in np.unique(D["year"]):
                g0 = np.where((D["type"] == t) & (D["year"] == y) & ~D["partial"])[0]
                # categories share a neighbour search when they share extra program features
                sets = collections.defaultdict(list)
                for k in CATEGORIES:
                    extra = tuple(CATEGORIES[k].get("program", ())) if mode == "cmi" else ()
                    sets[extra].append(k)
                for extra, cats in sets.items():
                    X = np.column_stack([D[f][g0] for f in list(feats) + list(extra)])
                    have = np.isfinite(X).all(axis=1)
                    g, X = g0[have], X[have]
                    if len(g) < 50:
                        continue
                    Z = robust_scale(X)
                    plain = [k for k in cats if not CATEGORIES[k].get("stratify")]
                    strat = [k for k in cats if CATEGORIES[k].get("stratify")]
                    if plain:
                        nn = NearestNeighbors(n_neighbors=min(len(g), POOL + 1)).fit(Z)
                        _, idx = nn.kneighbors(Z)
                        for row, cand in zip(g, idx):
                            cand = g[cand]
                            cand = cand[D["ccn"][cand] != D["ccn"][row]]
                            for k in plain:
                                ok = cand[D["ok_" + k][cand]][:K_PEERS]
                                if len(ok) >= 10:
                                    res[mode][k]["peer_med"][row] = np.median(D["unit_" + k][ok])
                                    res[mode][k]["peers"][row] = ok
                    if not strat:
                        continue
                    # stratified categories: nearest neighbours within the same stratum only;
                    # strata too thin in this year fall back to the same groups without region
                    lab = D["stratum"][g].copy()
                    vals, counts = np.unique(lab, return_counts=True)
                    thin = set(vals[counts < MIN_STRATUM])
                    lab = np.array([("any|" + v.split("|", 1)[1]) if v in thin else v for v in lab])
                    for st in np.unique(lab):
                        sub = np.where(lab == st)[0]
                        if len(sub) < 11:
                            continue
                        nn2 = NearestNeighbors(n_neighbors=min(len(sub), POOL + 1)).fit(Z[sub])
                        _, idx2 = nn2.kneighbors(Z[sub])
                        for r_local, c_local in zip(sub, idx2):
                            row = g[r_local]
                            cand = g[sub[c_local]]
                            cand = cand[D["ccn"][cand] != D["ccn"][row]]
                            for k in strat:
                                ok = cand[D["ok_" + k][cand]][:K_PEERS]
                                if len(ok) >= 10:
                                    res[mode][k]["peer_med"][row] = np.median(D["unit_" + k][ok])
                                    res[mode][k]["peers"][row] = ok
    # how well do peers predict a hospital's unit cost, against the plain year median?
    for k in CATEGORIES:
        checks[k] = {}
        for mode in MODES:
            m = (D["type"] == "STH") & D["ok_" + k] & np.isfinite(res[mode][k]["peer_med"]) & (D["year"] >= 2013)
            if mode == "basic":
                m &= np.isfinite(D["log_cmi"])
            y = np.log(D["unit_" + k][m])
            yr = D["year"][m]
            base = np.array([np.median(y[yr == v]) for v in yr])
            pred = np.log(res[mode][k]["peer_med"][m])
            ss = ((y - y.mean()) ** 2).sum()
            checks[k][mode] = {"n": int(m.sum()),
                               "r2_peer_median": r4(1 - ((y - pred) ** 2).sum() / ss),
                               "r2_year_median": r4(1 - ((y - base) ** 2).sum() / ss)}
    return D, res, checks


def gap_pct(D, res, mode, k):
    return D["unit_" + k] / res[mode][k]["peer_med"] - 1


# Intent: show whether hospitals that ran high ever came back in line, so a gap reads as something that
# can move. This describes what happened. It doesn't say what caused it.
def episodes(D, res, mode, k, latest_year):
    """Hospital-years well on the wrong side of peers, with a result three years later.

    Wrong side means 15%+ above peers for spend, 15%+ below for reinvestment.
    Gaps are returned signed so that positive is always unfavorable.
    An episode is dropped when the hospital's own unit cost more than halved or
    more than doubled, or ended more than 40% on the favorable side: moves that
    large are usually a change in how costs were booked, not in how the
    hospital ran.
    """
    sign = -1.0 if CATEGORIES[k]["direction"] == "higher" else 1.0
    g = sign * gap_pct(D, res, mode, k)
    usable = D["ok_" + k] & np.isfinite(g)
    pos = {(c, y): i for i, (c, y) in enumerate(zip(D["ccn"], D["year"]))}
    unit = D["unit_" + k]
    out = []
    for i in np.where(usable & (g >= ABOVE) & (D["year"] <= latest_year - HORIZON))[0]:
        j = pos.get((D["ccn"][i], D["year"][i] + HORIZON))
        if j is None or not usable[j]:
            continue
        ratio = unit[j] / unit[i]
        if not (0.5 <= ratio <= 2.0) or g[j] < -0.4:
            continue
        out.append((i, j, g[i], g[j]))
    return out


# Compare each hospital with similar past cases, one per hospital, so a hospital with several bad years
# can't dominate the rate.
def turnarounds(D, res, mode, k, query_rows, latest_year, feats, k_eps=40):
    """For each query row, the base rate of closing a similar gap and the closest examples."""
    eps = episodes(D, res, mode, k, latest_year)
    if len(eps) < 30:
        return {}, None
    ei = np.array([e[0] for e in eps])
    X = np.column_stack([D[f][ei] for f in feats])
    keep = np.isfinite(X).all(axis=1)
    eps = [e for e, kk in zip(eps, keep) if kk]
    ei, X = ei[keep], X[keep]
    med = np.median(X, axis=0)
    q75, q25 = np.percentile(X, [75, 25], axis=0)
    span = np.where(q75 > q25, q75 - q25, 1.0)
    Z = np.clip((X - med) / span, -3, 3)
    nn = NearestNeighbors(n_neighbors=min(len(ei), k_eps * 4)).fit(Z)
    closed_all = np.array([e[3] <= CLOSED for e in eps])
    overall = {"episodes": len(eps), "closed": int(closed_all.sum())}
    out = {}
    q = [r for r in query_rows if np.isfinite([D[f][r] for f in feats]).all()]
    if not q:
        return out, overall
    Zq = np.clip((np.column_stack([D[f][q] for f in feats]) - med) / span, -3, 3)
    _, idx = nn.kneighbors(Zq)
    for r, cand in zip(q, idx):
        seen, picked = {D["ccn"][r]}, []
        for c in cand:
            h = D["ccn"][ei[c]]
            if h in seen:
                continue
            seen.add(h)
            picked.append(c)
            if len(picked) == k_eps:
                break
        sel = [eps[c] for c in picked]
        closers = sorted([e for e in sel if e[3] <= CLOSED], key=lambda e: e[3] - e[2])[:3]
        out[r] = {"n": len(sel), "closed": sum(e[3] <= CLOSED for e in sel), "examples": closers}
    return out, overall
