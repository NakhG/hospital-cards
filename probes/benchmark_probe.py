"""Step 2 of the methods review: a benchmark that does not depend on where hospitals book supplies.

    HC_DATA_DIR=<data folder> python probes/benchmark_probe.py

Second pass, after the methods review of the first (FIX_LIST.md, reviews/2026-12-02_benchmark_probe.md).

Measures, general acute hospitals, full-year reports, 2019 to 2024:
  S   supplies on the cost report's supply lines: Worksheet A col 7, lines 14, 71, 72
  D   drugs on its drug lines: col 7, lines 15, 73
  N   all non-salary clinical cost: col 2 (before reclassification) on lines 14, 15, 30 to 117,
      routine units included. The same total wherever a hospital books a supply.
  B   booking share: (S + D) / N. High when a hospital books supplies on the supply lines.
Raw worksheets are joined on provider and reporting period; coverage is printed.

Engine: log(cost per adjusted discharge) regressed, year by year, on Medicare MS-DRG case mix,
surgical and device-intensive share, Medicare APC outpatient case mix and high-intensity share,
outpatient/inpatient Medicare volume, outpatient revenue share, beds, log residents per bed, rural,
Medicaid day share, specialty programs, 340B (current registration) and state fixed effects (prices and
wages). Fitted, then refitted after dropping residuals beyond the 1st and 99th percentile; every
hospital gets a residual from the refit, so the costliest are not hidden by the trim.

Flags: "costliest quarter" = residual above that year's 75th percentile, in both 2023 and 2024,
excluding hospital-years whose outpatient share moved more than 15 points.
  supply flag  costliest quarter on S both years, and on N both years (booking-neutral check)
  drug flag    costliest quarter on D both years (reported as a count only: public data cannot
               separate drug spend from outpatient infusion, specialty pharmacy or 340B volume)
Dollars, supplies only, 2024: spend above the level marking the costliest quarter for a hospital
with that profile, exp(fitted + q75) x adjusted discharges. An upper bound on what is worth a look.
Systems from AHRQ's Compendium (stg_ahrq_hospital), not the home office field.
"""
import os, re, pathlib, collections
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
print("coverage of non-salary clinical cost:", {y: f"{sum(1 for k in H if k[1] == y and k in N)}/{sum(1 for k in H if k[1] == y)}" for y in YEARS})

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
print("R^2, 2024:", {m: round(R2[(m, 2024)], 2) for m in ("S", "D", "N")})


def corr(m, a, b):
    ks = [c for (c, _) in R[(m, b)] if (c, a) in R[(m, a)]]
    x = np.array([R[(m, a)][(c, a)][0] for c in ks]); z = np.array([R[(m, b)][(c, b)][0] for c in ks])
    return np.corrcoef(x, z)[0, 1]


for m in ("S", "D", "N"):
    print(f"persistence {m}: 1 year {corr(m, 2023, 2024):.2f}, 3 years {corr(m, 2020, 2023):.2f}")

jump = {k for k in H if (k[0], k[1] - 1) in H and H[k]["ops"] is not None and H[(k[0], k[1] - 1)]["ops"] is not None
        and abs(H[k]["ops"] - H[(k[0], k[1] - 1)]["ops"]) > 0.15}


def top(m, y):
    r = R[(m, y)]; q = np.quantile([v[0] for v in r.values()], .75)
    return {c for (c, yy), v in r.items() if v[0] > q and (c, yy) not in jump}, q


(s4, qs), (s3, _) = top("S", 2024), top("S", 2023)
(n4, _), (n3, _) = top("N", 2024), top("N", 2023)
(d4, _), (d3, _) = top("D", 2024), top("D", 2023)
s_only = s4 & s3
sup = s_only & n4 & n3
drug = d4 & d3
base = sum(1 for k in R[("S", 2024)] if (k[0], 2023) in R[("S", 2023)])
print(f"\nhospitals with a supply residual both years: {base}")
print(f"costliest quarter on supplies both years: {len(s_only)}; also on non-salary clinical cost both years: {len(sup)}")
print(f"costliest quarter on drugs both years: {len(drug)}; on both supplies (confirmed) and drugs: {len(sup & drug)}")

# booking check: does booking share still tilt the supply flags?
Bsh = {c: (H[(c, 2024)]["sup"] + H[(c, 2024)]["drg"]) / N[(c, 2024)] for c in {k[0] for k in R[("S", 2024)]}
       if (c, 2024) in N and N[(c, 2024)] and H[(c, 2024)]["sup"] and H[(c, 2024)]["drg"]}
qb = np.quantile(list(Bsh.values()), [.25, .75])
for lab, g in (("supply lines only", s_only), ("confirmed", sup)):
    v = [Bsh[c] for c in g if c in Bsh]
    print(f"booking share, {lab}: top quarter {np.mean(np.array(v) >= qb[1]):.0%}, bottom quarter {np.mean(np.array(v) <= qb[0]):.0%} (25% each if booking plays no part)")

# geography after state fixed effects
st = collections.Counter(H[(c, 2024)]["state"] for c in sup)
allst = collections.Counter(H[k]["state"] for k in R[("S", 2024)])
print("confirmed supply flags by state (flagged of benchmarked), largest:", [(s, st[s], allst[s]) for s, _ in st.most_common(6)])

dol = {c: H[(c, 2024)]["sup"] - R[("S", 2024)][(c, 2024)][1] * np.exp(qs) * H[(c, 2024)]["adj"] for c in sup}
v = sorted(dol.values(), reverse=True)
print(f"\nsupply dollars above the costliest-quarter level, 2024, confirmed flags: ${sum(v) / 1e9:.2f}B over {len(v)}; "
      f"top 10 hold {sum(v[:10]) / sum(v):.0%}, top 25 {sum(v[:25]) / sum(v):.0%}; median ${np.median(v) / 1e6:.1f}M")
print(f"level marking the costliest quarter: {np.exp(qs) - 1:+.0%} against expected")
sysn = collections.Counter(c in ahrq for c in sup)
print(f"confirmed supply flags in an AHRQ system: {sysn[True]}, not in one: {sysn[False]}; "
      f"share of all benchmarked in a system: {np.mean([k[0] in ahrq for k in R[('S', 2024)]]):.0%}")
names = dict(con.sql("select ccn, hospital_name from fct_hospital_squeeze where is_current").fetchall())
print("top 15 by supply dollars:")
for c in sorted(dol, key=lambda c: -dol[c])[:15]:
    h = H[(c, 2024)]
    print(f"  {c} {names.get(c, '')[:34]:34} {h['state']} beds {h['beds']:>5.0f} op {h['ops'] or 0:.2f} "
          f"${dol[c] / 1e6:6.1f}M above, supply resid {R[('S', 2024)][(c, 2024)][0]:+.2f}, N resid {R[('N', 2024)][(c, 2024)][0]:+.2f}, "
          f"booking {Bsh.get(c, float('nan')):.2f}")
