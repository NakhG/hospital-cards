"""Exit label probe: is the "left Medicare" label mostly mergers of healthy
hospitals, and do trajectory features add anything?

Part 1  What exiting hospitals looked like before they left, by exit type.
        If unresolved "merger, closure" exits looked like known mergers, the
        label is mostly noise. If they looked much worse, it is mostly real.
Part 2  How specific a "days cash under 15" rule is.
Part 3  Trajectory features (three-year change in discharges, occupancy and
        margin), and change relative to sister hospitals in the same system,
        scored on query year 2022, which no earlier test used. Its three-year
        window runs to September 2026, the edge of the termination data, so
        late exits may be missing.

Exploratory. General acute hospitals, full-year reports.

    python probes/exit_label_probe.py
"""
import os
import pathlib

import duckdb
import numpy as np
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import roc_auc_score

from twins_backtest import AXES, EVENT_TYPES, DROP_TYPES, WINDOW_YEARS, scale_by_year

DATA = pathlib.Path(os.environ.get("HC_DATA_DIR", pathlib.Path.home() / "hc-data"))
TREND = ["d_discharges", "d_occupancy", "d_margin"]

con = duckdb.connect(str(DATA / "warehouse.duckdb"), read_only=True)
con.sql(f"""
create temp table hy as
select
    m.ccn, m.file_year, f.fy_end_date,
    {", ".join("m." + a for a in AXES[:-1])},
    ln(m.beds) as log_beds, m.beds,
    f.discharges,
    f.fund_balance / nullif(f.total_assets, 0) as equity_ratio,
    (coalesce(f.cash, 0) + coalesce(f.temporary_investments, 0))
        / nullif((f.operating_expense - coalesce(f.depreciation, 0)) / f.period_days, 0) as days_cash,
    f.has_home_office, f.home_office_number,
    e.exit_type, e.termination_date, e.last_filed_year
from hospital_card_metrics m
join fct_hospital_year f using (hospital_year_id)
join dim_hospital_exit e on e.ccn = m.ccn
where m.facility_type = 'STH' and not m.is_partial_year and m.beds > 0
""")


def show(title, query):
    print(f"\n--- {title}")
    for row in con.sql(query).fetchall():
        print("  ", row)


# ------------------------------------------------------------------ part 1
print("PART 1. Each exiting hospital's last full-year report before its final one (exits since 2016)")
show("exit type, hospitals, median margin, share with positive margin, median occupancy, median beds, "
     "share with a home office, median equity ratio where no home office (n)",
     """
with last_before as (
    select *, row_number() over (partition by ccn order by file_year desc) as rn
    from hy
    where exit_type <> 'active' and file_year < last_filed_year and termination_date >= date '2016-01-01'
)
select exit_type, count(*),
       round(median(patient_services_margin), 3),
       round(100 * avg(case when patient_services_margin > 0 then 1 else 0 end), 0),
       round(median(occupancy), 2), round(median(beds)),
       round(100 * avg(case when has_home_office then 1 else 0 end), 0),
       round(median(equity_ratio) filter (where has_home_office = false), 2),
       count(*) filter (where has_home_office = false)
from last_before where rn = 1 group by 1 order by 2 desc""")
show("for comparison, hospitals still active, reports 2016 to 2022 (same columns)",
     """
select 'active', count(*),
       round(median(patient_services_margin), 3),
       round(100 * avg(case when patient_services_margin > 0 then 1 else 0 end), 0),
       round(median(occupancy), 2), round(median(beds)),
       round(100 * avg(case when has_home_office then 1 else 0 end), 0),
       round(median(equity_ratio) filter (where has_home_office = false), 2),
       count(*) filter (where has_home_office = false)
from hy where exit_type = 'active' and file_year between 2016 and 2022""")

# ------------------------------------------------------------------ part 2
print("\nPART 2. How specific is 'days cash under 15'?")
show("group, hospital-years 2016 to 2022, share with days cash under 15",
     """
select case when exit_type = 'active' then 'still active' else 'later exited' end
       || case when has_home_office then ', has home office' else ', no home office' end,
       count(*), round(100 * avg(case when days_cash < 15 then 1 else 0 end), 0)
from hy where file_year between 2016 and 2022 and has_home_office is not null group by 1 order by 1""")

# ------------------------------------------------------------------ part 3
print("\nPART 3. Trajectory features, scored on query year 2022")
rows = con.sql(f"""
with t as (
    select a.*,
        ln(a.discharges / nullif(b.discharges, 0))            as d_discharges,
        a.occupancy - b.occupancy                             as d_occupancy,
        a.patient_services_margin - b.patient_services_margin as d_margin
    from hy a join hy b on b.ccn = a.ccn and b.file_year = a.file_year - 3
    where a.discharges > 0 and b.discharges > 0
      and not (a.exit_type <> 'active' and a.file_year >= a.last_filed_year)
),
s as (
    select *,
        d_discharges - median(d_discharges) over (partition by home_office_number, file_year) as rel_discharges,
        count(*) over (partition by home_office_number, file_year)                             as sisters
    from t
)
select ccn, file_year, fy_end_date, {", ".join(AXES)}, {", ".join(TREND)},
       case when home_office_number is not null and sisters >= 4 then rel_discharges end as rel_discharges,
       exit_type, termination_date
from s order by ccn, file_year
""").fetchall()
con.close()

year = np.array([r[1] for r in rows])
n_core, n_tr = len(AXES), len(TREND)
X = np.array([[np.nan if v is None else float(v) for v in r[3:3 + n_core + n_tr]] for r in rows])
rel = np.array([np.nan if r[3 + n_core + n_tr] is None else float(r[3 + n_core + n_tr]) for r in rows])
event = np.zeros(len(rows), dtype=bool)
dropped = np.zeros(len(rows), dtype=bool)
for i, r in enumerate(rows):
    fy_end, exit_type, term = r[2], r[-2], r[-1]
    if term is None or exit_type == "active":
        continue
    if 0 <= (term - fy_end).days <= 365 * WINDOW_YEARS:
        if exit_type in EVENT_TYPES:
            event[i] = True
        elif exit_type in DROP_TYPES:
            dropped[i] = True
ok = ~np.isnan(X).any(axis=1) & ~dropped
year, X, rel, event = year[ok], X[ok], rel[ok], event[ok]
Z = scale_by_year(X, year)

Y = 2022
q = year == Y
c = year <= Y - (WINDOW_YEARS + 1)
y = event[q]
print(f"  {q.sum():,} hospitals with a report three years earlier, {y.sum()} exits; "
      f"{c.sum():,} candidate hospital-years ({event[c].sum()} exits), years {year[c].min()} to {year[c].max()}")
core = LogisticRegression(max_iter=2000, class_weight="balanced").fit(Z[c][:, :n_core], event[c])
full = LogisticRegression(max_iter=2000, class_weight="balanced").fit(Z[c], event[c])
rng = np.random.default_rng(5)


def auc_ci(score):
    b = []
    for _ in range(1000):
        s = rng.integers(0, len(y), len(y))
        if y[s].any():
            b.append(roc_auc_score(y[s], score[s]))
    lo, hi = np.percentile(b, [2.5, 97.5])
    return f"{roc_auc_score(y, score):.3f} ({lo:.3f} to {hi:.3f})"


s_core = core.predict_proba(Z[q][:, :n_core])[:, 1]
s_full = full.predict_proba(Z[q])[:, 1]
print(f"  core axes:               AUC {auc_ci(s_core)}")
print(f"  core axes + trajectory:  AUC {auc_ci(s_full)}")
d = []
for _ in range(2000):
    s = rng.integers(0, len(y), len(y))
    if y[s].any():
        d.append(roc_auc_score(y[s], s_full[s]) - roc_auc_score(y[s], s_core[s]))
print(f"  difference: {roc_auc_score(y, s_full) - roc_auc_score(y, s_core):+.3f} "
      f"({np.percentile(d, 2.5):+.3f} to {np.percentile(d, 97.5):+.3f})")
for j, name in enumerate(TREND):
    print(f"  {name} alone: AUC {roc_auc_score(y, -X[q][:, n_core + j]):.3f}; "
          f"weight in the combined model {full.coef_[0][n_core + j]:+.2f}")

sys_q = q & ~np.isnan(rel)
if event[sys_q].sum() >= 5:
    ys = event[sys_q]
    print(f"  system hospitals with at least three sisters: {sys_q.sum():,}, {ys.sum()} exits. "
          f"own discharge change alone AUC {roc_auc_score(ys, -X[sys_q][:, n_core]):.3f}; "
          f"change relative to sisters alone AUC {roc_auc_score(ys, -rel[sys_q]):.3f}")
else:
    print(f"  system hospitals with at least three sisters: {sys_q.sum():,}, only {event[sys_q].sum()} exits; too few to score")
