"""Booking-proof supply benchmark for the site: which hospitals sit in the costliest quarter.

    python export/export_benchmark.py

Writes site/data/benchmark.json. Method, tests and reviews: probes/benchmark_probe.py,
FIX_LIST.md, $HC_DATA_DIR/reviews/2026-12-02_benchmark_probe*.md. In short:
log(cost per adjusted discharge) is regressed, year by year, on Medicare MS-DRG and APC service mix,
size, teaching, specialty programs, 340B and state; the residual is the gap. A hospital is flagged on
supplies when its supply-line gap and its all-non-salary clinical gap are both in the costliest quarter
in both of the last two years. Dollars are supplies only, above the costliest-quarter level, and are an
upper bound. Drug flags are a count only. Each flag carries confidence notes where Medicare data
describe the hospital poorly.
"""
import os, re, pathlib, collections
import json
import duckdb, numpy as np

DATA = pathlib.Path(os.environ.get("HC_DATA_DIR", pathlib.Path.home() / "hc-data"))
con = duckdb.connect(str(DATA / "warehouse.duckdb"), read_only=True)
YEARS = (2019, 2020, 2021, 2022, 2023, 2024)

rows = con.sql(f"""
  select s.ccn, s.file_year, s.adjusted_discharges, s.supplies_implants_cost, s.drugs_cost, s.beds, s.residents_per_bed,
         s.outpatient_share, s.medicaid_day_share, s.rural_urban, s.state,
         p.p_chemo, p.p_burn, p.p_open_heart, p.p_trauma, p.p_transplant_center, p.onc_share, p.implant_share
  from fct_supply_spend s join fct_hospital_year f using (hospital_year_id)
  left join int_program_mix p using (hospital_year_id)
  where s.facility_type = 'STH' and not s.is_partial_year and s.file_year in {YEARS} and s.adjusted_discharges > 0""").fetchall()
cols = ["ccn", "year", "adj", "sup", "drg", "beds", "rpb", "ops", "mcd", "rural", "state",
        "p_chemo", "p_burn", "p_oh", "p_trauma", "p_tx", "onc", "impl"]
H = {(r[0], r[1]): dict(zip(cols, r)) for r in rows}

# Every non-salary clinical cost, as a second measure. Hospitals book supplies on different lines, so a
# hospital can look costly on the supply line alone. This total doesn't change when a cost moves between
# those lines.
N = dict(((c, y), v) for c, y, v in con.sql(f"""
  with raw as (select ccn, fy_begin_date, fy_end_date, max(cast(rpt_rec_num as bigint))::varchar rr
               from stg_hcris_rpt group by 1, 2, 3)
  select f.ccn, f.file_year, sum(n.value)
  from fct_hospital_year f
  join raw r on r.ccn = f.ccn and r.fy_begin_date = f.fy_begin_date and r.fy_end_date = f.fy_end_date
  join stg_hcris_nmrc n on n.rpt_rec_num = r.rr
  where f.facility_type = 'STH' and f.file_year in {YEARS} and n.wksht_cd = 'A000000' and n.clmn_num = '00200'
    and (substr(n.line_num, 1, 3) in ('014', '015') or substr(n.line_num, 1, 3) between '030' and '117')
  group by 1, 2""").fetchall())
_cov = ("coverage", {y: f"{sum(1 for k in H if k[1] == y and k in N)}/{sum(1 for k in H if k[1] == y)}" for y in YEARS})

# Service mix is read from Medicare's procedure descriptions: how much of a hospital's work is surgical,
# and how much uses a device. Implants cost more than most care, so without this an orthopedic hospital
# would look wasteful.
SURG = re.compile(r"PROCEDURE|REPLACEMENT|IMPLANT|BYPASS|FUSION|CRANIOTOMY|AMPUTATION|TRANSPLANT|O\.R\.|EXCISION|RESECTION|GRAFT|"
                  r"PACEMAKER|DEFIBRILLATOR|STENT|VALVE|ECMO|TRACHEOSTOMY|SPINAL|LAPAROSCOPIC|CESAREAN|HYSTERECTOMY|MASTECTOMY|"
                  r"PROSTATECTOMY|NEPHRECTOMY|COLECTOMY|APPENDECTOMY|CHOLECYSTECTOMY|AORTIC|CARDIOVERTER|ABLATION")
DEV = re.compile(r"IMPLANT|REPLACEMENT|PACEMAKER|DEFIBRILLATOR|CARDIOVERTER|STENT|VALVE|FUSION|DEVICE|ECMO|ASSIST")
ip, op = collections.defaultdict(lambda: [0.0] * 4), collections.defaultdict(lambda: [0.0] * 3)
for y in YEARS:
    drg = con.sql(f"""select "Rndrng_Prvdr_CCN", "DRG_Desc", cast("Tot_Dschrgs" as double), cast("Avg_Tot_Pymt_Amt" as double)
        from read_parquet('{(DATA / f"raw/drg/drg_{y}.parquet").as_posix()}') where try_cast("Tot_Dschrgs" as double) > 0""").fetchall()
    w = collections.defaultdict(lambda: [0.0, 0.0])
    for c, d, n, p in drg: w[d][0] += n * p; w[d][1] += n
    wt = {d: a / b for d, (a, b) in w.items()}; mean = sum(n * wt[d] for _, d, n, _ in drg) / sum(n for _, _, n, _ in drg)
    for c, d, n, p in drg:
        x = ip[(c, y)]; x[0] += n; x[1] += n * wt[d] / mean; x[2] += n * bool(SURG.search(d or "")); x[3] += n * bool(DEV.search(d or ""))
    opp = con.sql(f"""select "Rndrng_Prvdr_CCN", "APC_Cd", cast("CAPC_Srvcs" as double), cast("Avg_Mdcr_Alowd_Amt" as double)
        from read_parquet('{(DATA / f"raw/opps/opps_{y}.parquet").as_posix()}')
        where try_cast("CAPC_Srvcs" as double) > 0 and try_cast("Avg_Mdcr_Alowd_Amt" as double) > 0""").fetchall()
    w = collections.defaultdict(lambda: [0.0, 0.0])
    for c, a, n, p in opp: w[a][0] += n * p; w[a][1] += n
    owt = {a: s / t for a, (s, t) in w.items()}; omean = sum(n * owt[a] for _, a, n, _ in opp) / sum(n for _, _, n, _ in opp)
    for c, a, n, p in opp:
        x = op[(c, y)]; x[0] += n; x[1] += n * owt[a] / omean; x[2] += n * owt[a] / omean * (owt[a] >= 2500)
p340 = {r[0]: r[1] for r in con.sql("select ccn, coalesce(participates_340b, false) from fct_hospital_squeeze where is_current").fetchall()}
ahrq = dict(con.sql("select ccn, ahrq_system_id from stg_ahrq_hospital where ahrq_system_id is not null").fetchall())
STATES = sorted({h["state"] for h in H.values() if h["state"]})


# Everything that could explain a higher cost for a legitimate reason. What these don't explain is the
# gap. A hospital with too little Medicare volume to describe is left out.
def feats(k):
    h, i, o = H[k], ip.get(k), op.get(k)
    if not i or i[0] < 50 or not o or o[0] < 100 or not h["state"]: return None
    return [np.log(i[1] / i[0]), i[2] / i[0], i[3] / i[0], np.log(o[1] / o[0]), o[2] / o[1], np.log(o[1] / i[1]),
            h["ops"] or 0, np.log(h["beds"] or 1), np.log1p(h["rpb"] or 0), 1.0 * (h["rural"] == "R"), h["mcd"] or 0,
            *(h[x] or 0 for x in ("p_chemo", "p_burn", "p_oh", "p_trauma", "p_tx", "onc", "impl")),
            1.0 * bool(p340.get(k[0])), *(1.0 * (h["state"] == s) for s in STATES[1:])]


def cost(name, k):
    h = H[k]
    v = {"S": h["sup"], "D": h["drg"], "N": N.get(k)}[name]
    return v if v and v > 0 else None


# Method: least squares on log cost, one year at a time, refitted without the most extreme 1% at each
# end. The nearest-neighbor benchmark in benchmark.py is easier to explain; this one adjusts for far
# more, which matters when naming hospitals.
def fit(name, year):
    ks, X, y = [], [], []
    for k in H:
        if k[1] != year: continue
        f, v = feats(k), cost(name, k)
        if f is None or v is None: continue
        ks.append(k); X.append(f); y.append(np.log(v / H[k]["adj"]))
    X = np.column_stack([np.ones(len(X)), np.array(X)]); y = np.array(y)
    b, *_ = np.linalg.lstsq(X, y, rcond=None)
    r = y - X @ b; lo, hi = np.percentile(r, [1, 99]); keep = (r > lo) & (r < hi)
    b, *_ = np.linalg.lstsq(X[keep], y[keep], rcond=None)
    res = y - X @ b
    r2 = 1 - res[keep].var() / y[keep].var()
    return {k: (r, np.exp(xb)) for k, r, xb in zip(ks, res, X @ b)}, r2


R, R2 = {}, {}
for m in ("S", "D", "N"):
    for y in YEARS:
        R[(m, y)], R2[(m, y)] = fit(m, y)




REPO = pathlib.Path(__file__).resolve().parent.parent
OUT = REPO / "site" / "data" / "benchmark.json"
Y1, Y0 = YEARS[-1], YEARS[-2]
jump = {k for k in H if (k[0], k[1] - 1) in H and H[k]["ops"] is not None and H[(k[0], k[1] - 1)]["ops"] is not None
        and abs(H[k]["ops"] - H[(k[0], k[1] - 1)]["ops"]) > 0.15}
q = {(m, y): float(np.quantile([v[0] for v in R[(m, y)].values()], .75)) for m in ("S", "D", "N") for y in (Y0, Y1)}
top = lambda m, y, c: (c, y) in R[(m, y)] and R[(m, y)][(c, y)][0] > q[(m, y)] and (c, y) not in jump
ctrl = dict(con.sql("select ccn, try_cast(f.control_type_code as integer) from fct_hospital_squeeze q join fct_hospital_year f using (ccn, file_year) where q.is_current").fetchall())
tested = sorted({c for (c, y) in R[("S", Y1)] if (c, Y0) in R[("S", Y0)]})
by = {}
for c in tested:
    h = H[(c, Y1)]
    sflag = top("S", Y0, c) and top("S", Y1, c) and top("N", Y0, c) and top("N", Y1, c)
    dflag = top("D", Y0, c) and top("D", Y1, c)
    notes = []
    ffs = ip[(c, Y1)][0] / h["adj"] if ip.get((c, Y1)) else None
    if ffs is not None and ffs < 0.025: notes.append("few_medicare")
    if ctrl.get(c) is not None and 7 <= ctrl[c] <= 13: notes.append("public")
    if (h["rpb"] or 0) >= 0.25: notes.append("academic")
    if (h["beds"] or 0) < 60: notes.append("small")
    sx = h["sup"] - R[("S", Y1)][(c, Y1)][1] * np.exp(q[("S", Y1)]) * h["adj"] if sflag else None
    nr = R[("N", Y1)].get((c, Y1))
    by[c] = {"s": round(float(np.exp(R[("S", Y1)][(c, Y1)][0]) - 1), 3),
             "n": None if nr is None else round(float(np.exp(nr[0]) - 1), 3),
             "sf": bool(sflag), "df": bool(dflag), "sx": None if sx is None else int(round(sx)), "notes": notes}
flag = [c for c in tested if by[c]["sf"]]
clean = [c for c in flag if not ({"few_medicare", "small"} & set(by[c]["notes"]))]
summary = {"year": Y1, "years": [Y0, Y1], "tested": len(tested),
           "supply_flags": len(flag), "supply_dollars": int(sum(by[c]["sx"] for c in flag)),
           "supply_flags_clean": len(clean), "supply_dollars_clean": int(sum(by[c]["sx"] for c in clean)),
           "supply_level": round(float(np.exp(q[("S", Y1)]) - 1), 3),
           "drug_flags": sum(1 for c in tested if by[c]["df"]),
           "notes_among_flags": {k: sum(1 for c in flag if k in by[c]["notes"]) for k in ("few_medicare", "public", "academic", "small")},
           "r2": {m: round(float(R2[(m, Y1)]), 2) for m in ("S", "D", "N")}}
OUT.write_text(json.dumps({"summary": summary, "by_ccn": by}, separators=(",", ":"), sort_keys=True) + chr(10), encoding="utf-8", newline=chr(10))
print(json.dumps(summary, indent=1))
