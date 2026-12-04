"""Thesis T7: when a hospital contracts out housekeeping or dietary, does that service's cost fall?

    HC_DATA_DIR=<data folder> python probes/contracting_switch_probe.py

Switchers move from their own staff (salary share of the line's direct cost >= 50% in t-2 and t-1) to a contractor
(<= 10% in t+1 and t+2); t is skipped. One switch per hospital, the earliest.

Outcome (revised after methods review, THESIS_LOG T7): the line's cost after overhead allocation (Worksheet B Part I,
the line's own column), as a log change from mean(t-2, t-1) to mean(t+1, t+2), against the median change of controls.
  - primary denominator: the line's own Worksheet B-1 allocation statistic (housekeeping: square feet or hours served;
    dietary: meals or patient days, as the hospital reports it), because cleaning cost follows space, not patient days
  - secondary: total dollars with no denominator, and per adjusted patient day (the first, unrevised measure)
Controls: own staff (>= 50% salary share) in all five years, same t, same bed band, same ownership (for-profit or not),
same census region, with at least 10 controls in the cell. Hospitals that switched both services in the same window
are kept and also reported apart (DROP_BOTH=1 drops them). Intervals: 2000 bootstrap draws that resample whole hospitals, switchers and controls both.
"""
import os, pathlib, collections
import duckdb, numpy as np

DATA = pathlib.Path(os.environ.get("HC_DATA_DIR", pathlib.Path.home() / "hc-data"))
con = duckdb.connect(str(DATA / "warehouse.duckdb"), read_only=True)
DROP_BOTH = bool(int(os.environ.get("DROP_BOTH", 0)))   # 1: drop hospitals that switched both services in one window
LINES = {"009": "housekeeping", "010": "dietary"}
REGION = {s: r for r, ss in {
    "NE": "CT ME MA NH RI VT NJ NY PA", "MW": "IL IN MI OH WI IA KS MN MO NE ND SD",
    "S": "DE DC FL GA MD NC SC VA WV AL KY MS TN AR LA OK TX PR", "W": "AZ CO ID MT NV NM UT WY AK CA HI OR WA"}.items()
    for s in ss.split()}
raw = con.sql("""
  with r as (select ccn, file_year, max(cast(rpt_rec_num as bigint))::varchar rr from stg_hcris_rpt group by 1, 2),
  a as (select rpt_rec_num, substr(line_num, 1, 3) l,
          sum(value) filter (where clmn_num = '00100') sal, sum(value) filter (where clmn_num = '00700') net
        from stg_hcris_nmrc where wksht_cd = 'A000000' and line_num in ('00900', '01000') group by 1, 2),
  b as (select rpt_rec_num, substr(line_num, 1, 3) l, sum(value) full_cost from stg_hcris_nmrc
        where wksht_cd = 'B000001' and line_num in ('00900', '01000') and clmn_num = substr(line_num, 1, 3) || '00' group by 1, 2),
  st as (select rpt_rec_num, '009' l, sum(value) stat from stg_hcris_nmrc
         where wksht_cd = 'B100000' and clmn_num = '00900' and line_num < '20000' and line_num <> '00900' group by 1
         union all
         select rpt_rec_num, '010' l, sum(value) from stg_hcris_nmrc
         where wksht_cd = 'B100000' and clmn_num = '01000' and line_num < '20000' and line_num <> '01000' group by 1)
  select r.ccn, r.file_year, a.l, a.sal, a.net, b.full_cost, st.stat, s.adjusted_patient_days, s.beds,
         h.control_type_code, h.state
  from r join a on a.rpt_rec_num = r.rr left join b on b.rpt_rec_num = r.rr and b.l = a.l
  left join st on st.rpt_rec_num = r.rr and st.l = a.l
  join fct_supply_spend s on s.ccn = r.ccn and s.file_year = r.file_year and s.facility_type = 'STH' and not s.is_partial_year
  left join fct_hospital_year h on h.ccn = r.ccn and h.file_year = r.file_year
  where s.adjusted_patient_days > 0""").fetchall()
D = collections.defaultdict(dict)        # (ccn, line) -> year -> dict
for c, y, l, sal, net, full, stat, apd, beds, ctl, state in raw:
    D[(c, l)][y] = dict(sal=sal or 0.0, net=net or 0.0, full=full, stat=stat, apd=apd, beds=beds or 0,
                        fp=ctl in (3, 4, 5, 6), reg=REGION.get(state, "?"))
print(f"hospital-year-lines: {len(raw):,}; hospital-lines: {len(D):,}")
band = lambda b: 0 if b < 100 else 1 if b < 300 else 2
share = lambda v: v["sal"] / v["net"] if v["net"] > 0 else None
inh, ctr = (lambda s: s >= 0.5), (lambda s: s <= 0.10)


def value(v, k):
    """k: 'full' total dollars, 'apd' per adjusted patient day, 'stat' per B-1 statistic unit."""
    if k in ("w", "days"):
        x = v.get("stat" if k == "w" else "apd"); return x if x and x > 0 else None
    f = v.get("full")
    if not f or f <= 0: return None
    if k == "full": return f
    d = v.get("apd") if k == "apd" else v.get("stat")
    return f / d if d and d > 0 else None


def window(ys, t, k, pre=(-2, -1), post=(1, 2)):
    try:
        a = [value(ys[t + d], k) for d in pre]; b = [value(ys[t + d], k) for d in post]
    except KeyError: return None
    if None in a or None in b: return None
    return np.log(np.mean(b)) - np.log(np.mean(a))


def switched(ys, t, frm=inh, to=ctr):
    yrs = [t - 2, t - 1, t + 1, t + 2]
    if not all(y in ys for y in yrs): return False
    sh = [share(ys[y]) for y in yrs]
    return None not in sh and frm(sh[0]) and frm(sh[1]) and to(sh[2]) and to(sh[3])


def cohort(line, frm=inh, to=ctr, drop_both=None):
    """Switch events (ccn, t, cell) and control observations (ccn, t, cell); cell = (t, band, for-profit, region)."""
    other = "010" if line == "009" else "009"
    drop_both = DROP_BOTH if drop_both is None else drop_both
    sw, ctl = {}, []
    for (c, l), ys in D.items():
        if l != line: continue
        for t in range(2013, 2023):
            yrs = [t - 2, t - 1, t, t + 1, t + 2]
            if t - 1 not in ys: continue
            v = ys[t - 1]; cell = (t, band(v["beds"]), v["fp"], v["reg"])
            if all(y in ys for y in yrs) and all((share(ys[y]) or 0) >= 0.5 for y in yrs):
                ctl.append((c, t, cell))
            elif switched(ys, t, frm, to) and c not in sw:
                if drop_both and switched(D.get((c, other), {}), t): continue
                sw[c] = (c, t, cell)
    return list(sw.values()), ctl


def effects(line, sw, ctl, k, pre=(-2, -1), post=(1, 2)):
    cm = collections.defaultdict(list)
    for c, t, cell in ctl:
        d = window(D[(c, line)], t, k, pre, post)
        if d is not None: cm[cell].append(d)
    out = []
    for c, t, cell in sw:
        d = window(D[(c, line)], t, k, pre, post)
        if d is not None and len(cm[cell]) >= 10: out.append(d - np.median(cm[cell]))
    return out


def boot(line, sw, ctl, k, draws=2000):
    """Resample whole hospitals, switchers and controls, and recompute control medians each draw."""
    rng = np.random.default_rng(1)
    sd = {c: window(D[(c, line)], t, k) for c, t, cell in sw}
    cbyh = collections.defaultdict(list)
    for c, t, cell in ctl:
        d = window(D[(c, line)], t, k)
        if d is not None: cbyh[c].append((cell, d))
    ch = list(cbyh); swl = [x for x in sw if sd[x[0]] is not None]
    meds = []
    for _ in range(draws):
        cm = collections.defaultdict(list)
        for i in rng.integers(0, len(ch), len(ch)):
            for cell, d in cbyh[ch[i]]: cm[cell].append(d)
        e = [sd[c] - np.median(cm[cell]) for c, t, cell in (swl[i] for i in rng.integers(0, len(swl), len(swl)))
             if len(cm[cell]) >= 10]
        if e: meds.append(np.median(e))
    return np.expm1(np.percentile(meds, 2.5)), np.expm1(np.percentile(meds, 97.5))


fmt = lambda e: f"n {len(e)}, median {np.expm1(np.median(e)):+.1%}, middle half {np.expm1(np.percentile(e, 25)):+.1%} to {np.expm1(np.percentile(e, 75)):+.1%}" if len(e) else "n 0"
for line, name in LINES.items():
    print(f"\n== {name} (line {line})")
    sw, ctl = cohort(line)
    other = "010" if line == "009" else "009"
    both = [x for x in sw if switched(D.get((x[0], other), {}), x[1])]
    print(f"  switch events {len(sw)}, of which {len(both)} switched {LINES[other]} in the same window; control observations {len(ctl)}")
    e = effects(line, both, ctl, "stat"); s1 = [x for x in sw if x not in both]; e1 = effects(line, s1, ctl, "stat")
    print(f"  per B-1 unit, both services switched: {fmt(e)}; this service alone: {fmt(e1)}")
    for k, lab in (("stat", "per unit of the B-1 statistic (primary)"), ("full", "total dollars"), ("apd", "per adjusted patient day")):
        e = effects(line, sw, ctl, k); lo, hi = boot(line, sw, ctl, k)
        print(f"  {lab}: {fmt(e)}; 95% hospital bootstrap {lo:+.1%} to {hi:+.1%}")
    print(f"  B-1 statistic itself (workload): {fmt(effects(line, sw, ctl, 'w'))}; adjusted patient days: {fmt(effects(line, sw, ctl, 'days'))}")
    for fp, lab in ((True, "for-profit"), (False, "nonprofit and government")):
        s = [x for x in sw if x[2][2] == fp]
        e = effects(line, s, ctl, "stat"); lo, hi = boot(line, s, ctl, "stat", 1000)
        print(f"  {lab}, per B-1 unit: {fmt(e)}; 95% {lo:+.1%} to {hi:+.1%}")
    print(f"  pre-trend (t-4,t-3 to t-2,t-1), per B-1 unit: {fmt(effects(line, sw, ctl, 'stat', (-4, -3), (-2, -1)))}")
    print(f"  persistence (to t+3, t+4), per B-1 unit: {fmt(effects(line, sw, ctl, 'stat', (-2, -1), (3, 4)))}")
    msw, mctl = cohort(line, ctr, inh)
    print(f"  mirror, contractor back to own staff, per B-1 unit: {fmt(effects(line, msw, ctl, 'stat'))}")
    # dollars: median total after-allocation cost before switching, times the total-dollar effect
    e = effects(line, sw, ctl, "full")
    lv = [np.mean([D[(c, line)][t + d]["full"] or 0 for d in (-2, -1)]) for c, t, cell in sw]
    if e:
        m = np.median(lv); lo, hi = boot(line, sw, ctl, "full", 1000)
        print(f"  before switching: median ${m / 1e6:.2f}M a year after allocation; total-dollar change at that median "
              f"${m * np.expm1(np.median(e)) / 1e3:+,.0f}K (interval ${m * lo / 1e3:+,.0f}K to ${m * hi / 1e3:+,.0f}K)")
    print(f"  for-profit share: switchers {np.mean([x[2][2] for x in sw]):.0%}, controls {np.mean([x[2][2] for x in ctl]):.0%}; "
          f"regions {collections.Counter(x[2][3] for x in sw).most_common()}")
