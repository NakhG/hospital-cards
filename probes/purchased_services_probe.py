"""Low-tech hospital services: in-house or bought, and which costs less?

    python probes/purchased_services_probe.py

The linen method (export_squeeze.linen_facts) applied to the other general service
cost centers that hospitals often contract out:
  line 6  maintenance and repairs     line 7  operation of plant
  line 8  laundry and linen           line 9  housekeeping
  line 10 dietary
Worksheet A column 1 is salaries, column 2 everything else (contracts, supplies).
In-house: salaries a quarter or more of direct cost. Contracted: salaries under 5%.
Cost per adjusted patient day is after overhead allocation (Worksheet B Part I
column for the same line), so an in-house department carries its share of
buildings, equipment and benefits. General acute hospitals, full-year reports.
Prints, per service: hospitals in each group, medians by size, the share contracted
by year, and median growth in cost per adjusted patient day.
"""
import os
import pathlib

import duckdb
import numpy as np

DATA = pathlib.Path(os.environ.get("HC_DATA_DIR", pathlib.Path.home() / "hc-data"))
con = duckdb.connect(str(DATA / "warehouse.duckdb"), read_only=True)
LINES = {"06": "maintenance and repairs", "07": "operation of plant", "08": "laundry and linen", "09": "housekeeping", "10": "dietary"}


def rows(line, year):
    return con.sql(f"""
        with r as (select rpt_rec_num, ccn from stg_hcris_rpt where file_year = {year}),
        a as (select rpt_rec_num, sum(value) filter (where clmn_num = '00100') as sal, sum(value) filter (where clmn_num = '00200') as oth
              from stg_hcris_nmrc where wksht_cd = 'A000000' and line_num like '0{line}%' and file_year = {year} group by 1),
        b as (select rpt_rec_num, sum(value) as cost from stg_hcris_nmrc
              where wksht_cd = 'B000001' and line_num = '0{line}00' and clmn_num = '0{line}00' and file_year = {year} group by 1)
        select r.ccn, coalesce(a.sal, 0), coalesce(a.oth, 0), b.cost, s.adjusted_patient_days, f.beds
        from a join b using (rpt_rec_num) join r using (rpt_rec_num)
        join fct_hospital_year f on f.ccn = r.ccn and f.file_year = {year} and not f.is_partial_year and f.facility_type = 'STH'
        join fct_supply_spend s using (hospital_year_id)
        where b.cost > 0 and s.adjusted_patient_days > 0 and coalesce(a.sal, 0) + coalesce(a.oth, 0) > 0""").fetchall()


year = con.sql("select max(file_year) from stg_hcris_nmrc where wksht_cd = 'B000001'").fetchall()[0][0]
med = lambda xs: round(float(np.median(xs)), 2) if len(xs) else None
for line, name in LINES.items():
    R = rows(line, year)
    share = lambda r: r[1] / (r[1] + r[2])
    inh = [r for r in R if share(r) >= 0.25]
    con_ = [r for r in R if share(r) < 0.05]
    print(f"\n{name} ({year}): {len(R)} hospitals, in-house {len(inh)}, contracted {len(con_)}")
    for lo, hi in ((0, 100), (100, 250), (250, 100000)):
        a = [r[3] / r[4] for r in inh if lo <= (r[5] or 0) < hi]
        b = [r[3] / r[4] for r in con_ if lo <= (r[5] or 0) < hi]
        print(f"  beds {lo}-{hi}: in-house ${med(a)} (n={len(a)}), contracted ${med(b)} (n={len(b)}) per adjusted patient day")
    trend = []
    for y in (2012, 2016, 2020, year):
        Ry = rows(line, y)
        if Ry:
            trend.append(f"{y} {np.mean([r[1] / (r[1] + r[2]) < 0.05 for r in Ry]):.0%}")
    print("  share contracted: " + ", ".join(trend))
    prev = {r[0]: r[3] / r[4] for r in rows(line, year - 1)}
    g = [r[3] / r[4] / prev[r[0]] - 1 for r in R if r[0] in prev and prev[r[0]] > 0]
    print(f"  median growth in cost per adjusted patient day, {year - 1} to {year}: {np.median(g):+.1%} (n={len(g)}); share growing 8%+: {np.mean(np.array(g) >= 0.08):.0%}")
