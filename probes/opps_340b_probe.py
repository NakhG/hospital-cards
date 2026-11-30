"""Does an independent estimate of Medicare's CY2027 340B rule agree with CMS's own?

    python probes/opps_340b_probe.py

The site uses CMS's facility-specific impact file (stg_opps_impact_2027): each
hospital's change beyond the 2.3% update. This probe builds a second estimate from
the cost report alone and compares the two, hospital by hospital.

Independent estimate (2024 reports):
  dc   Worksheet D Part V line 73 col 5, Medicare outpatient drug cost
  pay  Worksheet E Part B line 3, Medicare outpatient payments
  Payment-to-cost ratios: regress pay / total cost (D Part V line 202 col 5) on the
  drug share of cost, for 340B hospitals and others, with a reweighted fit that damps
  outliers. Intercept = non-drug ratio, intercept + slope = drug ratio.
  drug_pay = dc * drug ratio; nondrug = pay - drug_pay
  cut = k * drug_pay at 340B hospitals that are not rural sole community or cancer
        hospitals, with k set so cuts equal the 7.5% non-drug increase (budget neutral)
  net = cut - 0.075 * nondrug + 0.02 * nondrug if in Medicare before 2018 (POS date)
Compared as a share of each hospital's payments: correlation, rank correlation,
medians by group.
"""
import os
import pathlib

import duckdb
import numpy as np

DATA = pathlib.Path(os.environ.get("HC_DATA_DIR", pathlib.Path.home() / "hc-data"))
con = duckdb.connect(str(DATA / "warehouse.duckdb"), read_only=True)
rows = con.sql("""
    select q.ccn, q.participates_340b, q.entity_type_340b, q.rural_urban,
           f.mcr_opps_drug_cost, f.mcr_opps_total_cost, f.mcr_opps_payment,
           (select max(n.value) from stg_hcris_nmrc n where n.rpt_rec_num = f.rpt_rec_num
              and n.wksht_cd = 'S200001' and n.line_num = '03500') as sch,
           p.original_participation_date, i.opps_payment_2026, i.opps_payment_2027
    from fct_hospital_squeeze q
    join fct_hospital_year f on f.ccn = q.ccn and f.file_year = q.file_year and not f.is_partial_year
    left join stg_pos_hospital p on p.ccn = q.ccn
    left join stg_opps_impact_2027 i on i.ccn = q.ccn
    where q.is_current and f.mcr_opps_drug_cost > 0 and f.mcr_opps_total_cost > 0 and f.mcr_opps_payment > 0""").fetchall()

ratio = {}
for group in (True, False):
    x = np.array([(dc / tc, pay / tc) for _, b, _, _, dc, tc, pay, *_ in rows if bool(b) == group and 0.3 < pay / tc < 2])
    A = np.c_[np.ones(len(x)), x[:, 0]]
    w = np.ones(len(x))
    for _ in range(50):
        coef = np.linalg.lstsq(A * w[:, None], x[:, 1] * w, rcond=None)[0]
        w = 1 / np.maximum(np.abs(x[:, 1] - A @ coef), 1e-3) ** 0.5
    ratio[group] = coef.sum()
    print(f"{'340B' if group else 'other'}: n={len(x)} non-drug ratio {coef[0]:.3f}, drug ratio {coef.sum():.3f}")

est = []
for ccn, b, et, ru, dc, tc, pay, sch, start, p26, p27 in rows:
    affected = bool(b) and not (sch and sch > 0 and ru == "R") and et != "CAN"
    drug_pay = dc * ratio[bool(b)]
    est.append([ccn, bool(b), affected, drug_pay, max(pay - drug_pay, 0.0), start is None or start.year < 2018, pay, p26, p27])
k = 0.075 * sum(e[4] for e in est) / sum(e[3] for e in est if e[2])
both = []
for ccn, b, affected, drug_pay, nondrug, pre, pay, p26, p27 in est:
    net = (k * drug_pay if affected else 0) - 0.075 * nondrug + (0.02 * nondrug if pre else 0)
    if p26 and p26 > 0:
        both.append((b, -net / pay, p27 / p26 - 1.023))
b = np.array([x[0] for x in both]); ours = np.array([x[1] for x in both]); cms = np.array([x[2] for x in both])
rank = lambda v: np.argsort(np.argsort(v))
print(f"matched {len(both)}: correlation {np.corrcoef(ours, cms)[0, 1]:.2f}, rank {np.corrcoef(rank(ours), rank(cms))[0, 1]:.2f}")
for g, name in ((b, "in 340B"), (~b, "not in 340B")):
    print(f"  {name:12s} n={g.sum():5d} median change: CMS {np.median(cms[g]):+.1%}, cost report estimate {np.median(ours[g]):+.1%}")
