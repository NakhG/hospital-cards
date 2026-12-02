"""Do hospitals in one health system spend alike, once spend is measured and normalized properly?

    HC_DATA_DIR=<data folder> python probes/normalization_probe.py

Why: the site's supply measure is Worksheet A column 7 of lines 14, 71 and 72
(central supply, supplies charged to patients, implants). Where a hospital books
supplies is an accounting choice: many leave them in the operating room, cath lab
and other departments. A spread test on that measure partly tests bookkeeping.

Measures, general acute hospitals, full-year reports:
  M1  as on the site: supplies (A lines 14, 71, 72 col 7) + drugs (lines 15, 73 col 7)
  M2  booking-proof: Worksheet A column 2 ("other", non-salary cost, before
      reclassification) summed over central supply (14), pharmacy (15) and every
      ancillary, outpatient and other reimbursable line (50 to 117). Summing over
      all clinical lines makes it the same whichever department a supply sits in.
      It also carries purchased clinical services and equipment rental.
  M2r M2 plus routine inpatient units (lines 30 to 46), less contract labor.

Normalization: log(cost per adjusted discharge) regressed on what the hospital
treats and is, never on spending: estimated case mix (Medicare MS-DRG payment
weights), surgical and device-intensive share of Medicare discharges (MS-DRG
titles), Medicare outpatient case mix (APC payment weights) and outpatient
procedure intensity (Medicare OPPS by APC), outpatient revenue share, beds,
residents per bed, rural, Medicaid day share, specialty programs (open heart,
burn, trauma, transplant, chemotherapy, oncology, implant and radiation shares),
340B participation and census region. The residual is the gap to expected spend.

Tests on the residual, for systems (home office) with 5+ hospitals:
  persistence      correlation of a hospital's residual in consecutive years
  spread           median middle-half spread within systems against random groups
                   of the same sizes drawn from system hospitals (500 draws)
  between-system   share of residual variance explained by system, against random
  central purchase same, leaving out each system's largest hospital
  level            mean residual, system hospitals against independents
"""
import os, re, pathlib, collections
import duckdb, numpy as np

DATA = pathlib.Path(os.environ.get("HC_DATA_DIR", pathlib.Path.home() / "hc-data"))
con = duckdb.connect(str(DATA / "warehouse.duckdb"), read_only=True)
YEARS = (2022, 2023, 2024)
REGION = {}
for r, sts in {"NE": "CT ME MA NH RI VT NJ NY PA", "MW": "IL IN MI OH WI IA KS MN MO NE ND SD",
               "S": "DE FL GA MD NC SC VA DC WV AL KY MS TN AR LA OK TX", "W": "AZ CO ID MT NV NM UT WY AK CA HI OR WA"}.items():
    for s in sts.split(): REGION[s] = r

base = con.sql(f"""
  select s.ccn, s.file_year, f.rpt_rec_num, s.adjusted_discharges, s.supplies_implants_cost, s.drugs_cost,
         s.beds, s.residents_per_bed, s.outpatient_share, s.medicaid_day_share, s.rural_urban, s.state,
         coalesce(f.contract_labor, 0), f.home_office_number, f.inventory,
         p.p_chemo, p.p_burn, p.p_open_heart, p.p_trauma, p.p_transplant_center, p.onc_share, p.implant_share, p.rad_share
  from fct_supply_spend s
  join fct_hospital_year f using (hospital_year_id)
  left join int_program_mix p using (hospital_year_id)
  where s.facility_type = 'STH' and not s.is_partial_year and s.file_year in {YEARS}
    and s.adjusted_discharges > 0""").fetchall()
cols = ["ccn", "year", "rpt", "adj", "sup", "drg", "beds", "rpb", "ops", "mcd", "rural", "state", "contract", "ho", "inv",
        "p_chemo", "p_burn", "p_oh", "p_trauma", "p_tx", "onc", "impl", "rad"]
H = {(r[0], r[1]): dict(zip(cols, r)) for r in base}

# Worksheet A, column 2 and column 7, by line
wa = con.sql(f"""
  select f.ccn, f.file_year, substr(n.line_num, 1, 3) l, n.clmn_num, sum(n.value)
  from fct_hospital_year f
  -- The summary file's record number is a different CMS snapshot from the raw worksheets;
  -- match the raw report on provider and period, as fct_hospital_year does.
  join (select ccn, fy_begin_date, fy_end_date, max(cast(rpt_rec_num as bigint))::varchar rr
        from stg_hcris_rpt group by 1, 2, 3) r
    on r.ccn = f.ccn and r.fy_begin_date = f.fy_begin_date and r.fy_end_date = f.fy_end_date
  join stg_hcris_nmrc n on n.rpt_rec_num = r.rr
  where n.wksht_cd = 'A000000' and n.clmn_num in ('00200') and f.file_year in {YEARS}
    and (substr(n.line_num, 1, 3) in ('014', '015') or substr(n.line_num, 1, 3) between '030' and '117')
  group by 1, 2, 3, 4""").fetchall()
anc, rout = collections.Counter(), collections.Counter()
for c, y, l, col, v in wa:
    if l in ("014", "015") or "050" <= l <= "117": anc[(c, y)] += v or 0
    elif "030" <= l <= "046": rout[(c, y)] += v or 0

# Inpatient mix from Medicare discharges by MS-DRG (calendar year = file year)
SURG = re.compile(r"PROCEDURE|REPLACEMENT|IMPLANT|BYPASS|FUSION|CRANIOTOMY|AMPUTATION|TRANSPLANT|O\.R\.|EXCISION|RESECTION|GRAFT|"
                  r"PACEMAKER|DEFIBRILLATOR|STENT|VALVE|ECMO|TRACHEOSTOMY|SPINAL|LAPAROSCOPIC|CESAREAN|HYSTERECTOMY|MASTECTOMY|"
                  r"PROSTATECTOMY|NEPHRECTOMY|COLECTOMY|APPENDECTOMY|CHOLECYSTECTOMY|AORTIC|CARDIOVERTER|ABLATION")
DEV = re.compile(r"IMPLANT|REPLACEMENT|PACEMAKER|DEFIBRILLATOR|CARDIOVERTER|STENT|VALVE|FUSION|DEVICE|ECMO|ASSIST")
drg = con.sql(f"""
  select "Rndrng_Prvdr_CCN", data_year, "DRG_Desc", cast("Tot_Dschrgs" as double) n, cast("Avg_Tot_Pymt_Amt" as double) pay
  from read_parquet('{(DATA / "raw/drg/drg_*.parquet").as_posix()}')
  where data_year in {YEARS} and try_cast("Tot_Dschrgs" as double) > 0""").fetchall()
w = collections.defaultdict(lambda: [0.0, 0.0])
for c, y, d, n, p in drg: w[(y, d)][0] += n * p; w[(y, d)][1] += n
wt = {k: a / b for k, (a, b) in w.items()}
ip = collections.defaultdict(lambda: [0.0, 0.0, 0.0, 0.0])   # discharges, weighted, surgical, device
for c, y, d, n, p in drg:
    x = ip[(c, y)]; x[0] += n; x[1] += n * wt[(y, d)]; x[2] += n * bool(SURG.search(d or "")); x[3] += n * bool(DEV.search(d or ""))
ipmean = {y: sum(n * wt[(yy, d)] for c, yy, d, n, p in drg if yy == y) / sum(n for c, yy, d, n, p in drg if yy == y) for y in YEARS}

# Outpatient mix from Medicare OPPS by APC
opp = con.sql(f"""
  select "Rndrng_Prvdr_CCN", data_year, "APC_Cd", cast("CAPC_Srvcs" as double) n, cast("Avg_Mdcr_Alowd_Amt" as double) pay
  from read_parquet('{(DATA / "raw/opps/opps_*.parquet").as_posix()}')
  where data_year in {YEARS} and try_cast("CAPC_Srvcs" as double) > 0 and try_cast("Avg_Mdcr_Alowd_Amt" as double) > 0""").fetchall()
w = collections.defaultdict(lambda: [0.0, 0.0])
for c, y, a, n, p in opp: w[(y, a)][0] += n * p; w[(y, a)][1] += n
owt = {k: a / b for k, (a, b) in w.items()}
op = collections.defaultdict(lambda: [0.0, 0.0, 0.0])        # services, weighted, high-intensity weighted
for c, y, a, n, p in opp:
    x = op[(c, y)]; v = n * owt[(y, a)]; x[0] += n; x[1] += v; x[2] += v * (owt[(y, a)] >= 2500)
opmean = {y: sum(n * owt[(yy, a)] for c, yy, a, n, p in opp if yy == y) / sum(n for c, yy, a, n, p in opp if yy == y) for y in YEARS}


def features(h, k):
    i, o = ip.get(k), op.get(k)
    if not i or i[0] < 50 or not o or o[0] < 100: return None
    f = [np.log(i[1] / i[0] / ipmean[k[1]]), i[2] / i[0], i[3] / i[0],
         np.log(o[1] / o[0] / opmean[k[1]]), o[2] / o[1], np.log(o[1] / i[1]),
         h["ops"] or 0, np.log(h["beds"] or 1), h["rpb"] or 0, 1.0 * (h["rural"] == "R"), h["mcd"] or 0,
         *(h[x] or 0 for x in ("p_chemo", "p_burn", "p_oh", "p_trauma", "p_tx", "onc", "impl", "rad"))]
    reg = REGION.get(h["state"])
    f += [1.0 * (reg == r) for r in ("NE", "MW", "W")]
    return f


FEATS = ["case mix (log)", "surgical share", "device share", "OP case mix (log)", "OP high-intensity share", "OP/IP Medicare volume (log)",
         "outpatient revenue share", "beds (log)", "residents per bed", "rural", "Medicaid day share",
         "chemo", "burn", "open heart", "trauma", "transplant", "oncology share", "implant share", "radiation share", "NE", "MW", "W"]
p340 = {r[0]: r[1] for r in con.sql("select ccn, coalesce(participates_340b, false) from fct_hospital_squeeze where is_current").fetchall()}


def measure(name, h, k):
    if name == "M1": v = (h["sup"] or 0) + (h["drg"] or 0) if h["sup"] and h["drg"] else None
    elif name == "M2": v = anc.get(k)
    else: v = (anc.get(k) or 0) + (rout.get(k) or 0) - (h["contract"] or 0) if k in anc else None
    return v / h["adj"] if v and v > 0 else None


def fit(name, year):
    keys, X, y = [], [], []
    for k, h in H.items():
        if k[1] != year: continue
        f, v = features(h, k), measure(name, h, k)
        if f is None or v is None: continue
        keys.append(k); X.append(f + [1.0 * bool(p340.get(k[0]))]); y.append(np.log(v))
    X = np.column_stack([np.ones(len(X)), np.array(X)]); y = np.array(y)
    lo, hi = np.percentile(y, [1, 99]); keep = (y > lo) & (y < hi)          # drop filing extremes
    b, *_ = np.linalg.lstsq(X[keep], y[keep], rcond=None)
    res = y - X @ b
    r2 = 1 - res[keep].var() / y[keep].var()
    return {k: r for k, r, ok in zip(keys, res, keep) if ok}, r2, int(keep.sum())


def system_tests(r, rng, drop_largest=False, by_state=False):
    sys = collections.defaultdict(list)
    for (c, y), v in r.items():
        ho = H[(c, y)]["ho"]
        if ho: sys[ho].append((H[(c, y)]["beds"] or 0, v, H[(c, y)]["state"]))
    groups, states = [], []
    for ho, xs in sys.items():
        if drop_largest: xs = sorted(xs)[:-1]
        if len(xs) >= 5: groups.append(np.array([v for _, v, _ in xs])); states.append([s for _, _, s in xs])
    if by_state:
        # Null that keeps geography: shuffle values only among system hospitals in the same state,
        # so each random group has exactly the system's state footprint.
        st = np.concatenate([np.array(s) for s in states]); vals = np.concatenate(groups)
        idx = {s: np.where(st == s)[0] for s in set(st)}
        def draw():
            out = vals.copy()
            for s, ix in idx.items(): out[ix] = vals[rng.permutation(ix)]
            k = 0; gs = []
            for g in groups: gs.append(out[k:k + len(g)]); k += len(g)
            return gs
    pool = np.concatenate(groups); sizes = [len(g) for g in groups]
    iqr = lambda g: np.subtract(*np.quantile(g, [.75, .25]))
    def between(gs):
        m = np.concatenate([np.full(len(g), g.mean()) for g in gs]); return m.var() / np.concatenate(gs).var()
    real_s, real_b = np.median([iqr(g) for g in groups]), between(groups)
    sim_s, sim_b = [], []
    for _ in range(500):
        if by_state: gs = draw()
        else:
            p = rng.permutation(pool); k = 0; gs = []
            for s in sizes: gs.append(p[k:k + s]); k += s
        sim_s.append(np.median([iqr(g) for g in gs])); sim_b.append(between(gs))
    sim_s, sim_b = np.array(sim_s), np.array(sim_b)
    return dict(systems=len(groups), hospitals=len(pool), spread_real=real_s, spread_random=np.median(sim_s),
                spread_p=np.mean(sim_s <= real_s), between_real=real_b, between_random=np.median(sim_b),
                between_p=np.mean(sim_b >= real_b))


rng = np.random.default_rng(11)
RES = {}
for name in ("M1", "M2", "M2r"):
    print(f"\n=== {name} ===")
    R = {}
    for y in YEARS:
        R[y], r2, n = fit(name, y)
        print(f"{y}: {n} hospitals, R^2 of normalization {r2:.2f}")
    for a, b in ((2022, 2023), (2023, 2024)):
        both = [c for (c, yy) in R[b] if (c, a) in R[a]]
        x = np.array([R[a][(c, a)] for c in both]); z = np.array([R[b][(c, b)] for c in both])
        print(f"persistence {a}->{b}: corr {np.corrcoef(x, z)[0, 1]:.2f} over {len(both)} hospitals")
    RES[name] = R
    r = R[2024]
    t = system_tests(r, rng, by_state=True)
    print(f"2023, same-state null: spread real {t['spread_real']:.3f} vs {t['spread_random']:.3f} (p {t['spread_p']:.3f}); "
          f"between-system {t['between_real']:.3f} vs {t['between_random']:.3f} (p {t['between_p']:.3f})")
    t = system_tests(r, rng)
    print(f"spread (log points), {t['systems']} systems / {t['hospitals']} hospitals: real {t['spread_real']:.3f} vs random {t['spread_random']:.3f}; "
          f"share of random as tight {t['spread_p']:.3f}")
    print(f"between-system share of variance: real {t['between_real']:.3f} vs random {t['between_random']:.3f}; share of random as high {t['between_p']:.3f}")
    t = system_tests(r, rng, drop_largest=True)
    print(f"without each system's largest hospital: spread real {t['spread_real']:.3f} vs random {t['spread_random']:.3f} (p {t['spread_p']:.3f}); "
          f"between-system {t['between_real']:.3f} vs {t['between_random']:.3f} (p {t['between_p']:.3f})")
    sysv = np.array([v for (c, y), v in r.items() if H[(c, y)]["ho"]]); ind = np.array([v for (c, y), v in r.items() if not H[(c, y)]["ho"]])
    print(f"level: system hospitals {np.exp(sysv.mean()) - 1:+.1%} vs independents {np.exp(ind.mean()) - 1:+.1%} against expected "
          f"(n {len(sysv)} / {len(ind)})")

for y in (2023,):
    both = [k for k in RES["M1"][y] if k in RES["M2"][y]]
    a = np.array([RES["M1"][y][k] for k in both]); b = np.array([RES["M2"][y][k] for k in both])
    print(f"\n{y}: hospital gap under M1 against M2, corr {np.corrcoef(a, b)[0, 1]:.2f} over {len(both)}; "
          f"top quarter on M1 also top quarter on M2: {np.mean(b[a >= np.quantile(a, .75)] >= np.quantile(b, .75)):.0%}")
    share = np.array([((H[k]["sup"] or 0) + (H[k]["drg"] or 0)) / (anc.get(k) or np.nan) for k in both])
    print(f"site measure as share of booking-proof measure: median {np.nanmedian(share):.2f}, 10-90% {np.nanpercentile(share, 10):.2f}-{np.nanpercentile(share, 90):.2f}")
