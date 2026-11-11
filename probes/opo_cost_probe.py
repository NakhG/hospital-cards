"""Does a transplant program's organ acquisition cost follow its procurement organization?

    python probes/opo_cost_probe.py

For each organ, using each program's average log cost per usable organ over
2019 to 2024 (after removing the organ-year average), so every program counts
once:
  1. Share of the variation between programs explained by which OPO serves
     them, against the same share with OPO labels shuffled across programs.
     Shuffling keeps the number and size of groups, so it measures what 50-odd
     groups would explain by chance.
  2. The same after removing what volume and organ sources explain, using the
     gap against matched peers from export/export_transplant.py logic: here,
     a regression on log usable organs, share bought from OPOs, share
     transplanted here and living-donor share.
  3. Median cost per usable organ by the OPO's 2023 federal tier (2023 only).
Read-only; uses the warehouse built by dbt.
"""
import collections
import os
import pathlib

import duckdb
import numpy as np

DATA = pathlib.Path(os.environ.get("HC_DATA_DIR", pathlib.Path.home() / "hc-data"))
WAREHOUSE = pathlib.Path(os.environ.get("HC_WAREHOUSE", DATA / "warehouse.duckdb"))
RNG = np.random.default_rng(11)

con = duckdb.connect(str(WAREHOUSE), read_only=True)
rows = con.sql("""
    select m.organ, m.file_year, m.ccn, d.opo_code, d.opo_tier, ln(m.cost_per_usable_organ) as y,
           ln(t.usable_organs) as log_usable, m.share_from_opo, m.share_transplanted, m.living_donor_share,
           m.cost_per_usable_organ
    from transplant_program_metrics m
    join fct_transplant_program_year t using (program_year_id)
    join dim_transplant_hospital_opo d on d.ccn = m.ccn
    where not m.cost_per_usable_organ_implausible and m.cost_per_usable_organ > 0
      and t.usable_organs >= 5 and not t.is_partial_year
      and m.file_year between 2019 and 2024 and d.opo_code is not null
      and m.share_from_opo is not null and m.share_transplanted is not null and m.living_donor_share is not null
    order by m.organ, m.ccn, m.file_year
""").fetchall()
con.close()


def r2(y, groups):
    fit = np.zeros_like(y)
    for g in set(groups):
        fit[groups == g] = y[groups == g].mean()
    return 1 - ((y - fit) ** 2).sum() / ((y - y.mean()) ** 2).sum()


def test(y, opo):
    real = r2(y, opo)
    shuffled = np.mean([r2(y, RNG.permutation(opo)) for _ in range(500)])
    return real, shuffled


print("organ: programs, OPOs | share explained by OPO, raw (chance) | after volume and organ sources (chance) | 2023 median cost per usable organ, OPO tier 1 / 2 / 3")
for organ in ("kidney", "liver", "heart", "lung", "pancreas"):
    r = [x for x in rows if x[0] == organ]
    if len(r) < 100:
        continue
    yr = np.array([x[1] for x in r])
    y = np.array([x[5] for x in r], dtype=float)
    X = np.array([[x[6], x[7], x[8], x[9]] for x in r], dtype=float)
    for v in np.unique(yr):
        y[yr == v] -= y[yr == v].mean()
    A = np.column_stack([np.ones(len(y)), X])
    resid = y - A @ np.linalg.lstsq(A, y, rcond=None)[0]

    # one value per program
    by = collections.defaultdict(list)
    for x, a, b in zip(r, y, resid):
        by[x[2]].append((a, b, x[3]))
    progs = sorted(by)
    py = np.array([np.mean([v[0] for v in by[p]]) for p in progs])
    pr = np.array([np.mean([v[1] for v in by[p]]) for p in progs])
    po = np.array([by[p][0][2] for p in progs])
    (a, a0), (b, b0) = test(py, po), test(pr, po)

    tiers = np.array([x[4] for x in r])
    raw = np.array([x[10] for x in r])
    by_tier = []
    for t in (1, 2, 3):
        m = (tiers == t) & (yr == 2023)
        by_tier.append(f"${np.median(raw[m]) / 1000:.0f}K (n={m.sum()})" if m.sum() >= 3 else "n/a")
    print(f"  {organ}: {len(progs)}, {len(set(po))} | {a:.2f} ({a0:.2f}) | {b:.2f} ({b0:.2f}) | {' / '.join(by_tier)}")
