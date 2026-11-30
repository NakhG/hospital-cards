"""How is Medicare's CY2027 340B outpatient drug rule sized per hospital?

    python probes/opps_340b_probe.py

1. Payment-to-cost ratios on Medicare outpatient services (2024 reports): regress
   payments / cost (Worksheet E Part B line 3 over D Part V line 202 col 5) on the
   drug share of cost (D Part V line 73 col 5), separately for 340B hospitals and
   others, with an iteratively reweighted fit that damps outliers. The intercept is
   the non-drug ratio and intercept + slope the drug ratio. These set
   RULE_340B["drug_pay_ratio_*"] in export/export_squeeze.py.
2. Prints the rule's totals and largest losses from site/data/squeeze/summary.json.
"""
import json
import os
import pathlib

import duckdb
import numpy as np

DATA = pathlib.Path(os.environ.get("HC_DATA_DIR", pathlib.Path.home() / "hc-data"))
REPO = pathlib.Path(__file__).resolve().parent.parent
con = duckdb.connect(str(DATA / "warehouse.duckdb"), read_only=True)
rows = con.sql("""
    select f.mcr_opps_drug_cost / f.mcr_opps_total_cost, f.mcr_opps_payment / f.mcr_opps_total_cost, q.participates_340b
    from fct_hospital_squeeze q
    join fct_hospital_year f on f.ccn = q.ccn and f.file_year = q.file_year and not f.is_partial_year
    where q.is_current and f.mcr_opps_total_cost > 0 and f.mcr_opps_payment > 0 and f.mcr_opps_drug_cost > 0""").fetchall()
for group in (True, False):
    x = np.array([(s, p) for s, p, b in rows if bool(b) == group and 0.3 < p < 2])
    A = np.c_[np.ones(len(x)), x[:, 0]]
    w = np.ones(len(x))
    for _ in range(50):
        coef = np.linalg.lstsq(A * w[:, None], x[:, 1] * w, rcond=None)[0]
        w = 1 / np.maximum(np.abs(x[:, 1] - A @ coef), 1e-3) ** 0.5
    print(f"{'340B' if group else 'other'}: n={len(x)} non-drug ratio {coef[0]:.3f}, drug ratio {coef.sum():.3f}")
r = json.loads((REPO / "site" / "data" / "squeeze" / "summary.json").read_text(encoding="utf-8"))["rule_340b"]
print({k: v for k, v in r.items() if k != "largest_losses"})
for h in r["largest_losses"]:
    print(f"  {h['name'][:40]:40s} {h['state']} ${h['o340'] / 1e6:6.1f}M  {h['points'] * 100:.1f} pts")
