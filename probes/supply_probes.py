"""Supply-chain probes: linen, blood, organ acquisition.

Reproduces the figures quoted in SCOPING.md. Read-only.

    python probes/supply_probes.py

Needs HC_DATA_DIR (default ~/hc-data) with the dbt build already run.
"""
import os
import pathlib

import duckdb

DATA = pathlib.Path(os.environ.get("HC_DATA_DIR", pathlib.Path.home() / "hc-data"))
NMRC = f"read_parquet('{(DATA / 'raw' / 'hcris').as_posix()}/nmrc_*.parquet')"
RPT = f"read_parquet('{(DATA / 'raw' / 'hcris').as_posix()}/rpt_*.parquet')"

con = duckdb.connect()
con.sql(f"attach '{(DATA / 'warehouse.duckdb').as_posix()}' as wh (read_only)")


def show(title, query):
    print(f"\n--- {title}")
    for row in con.sql(query).fetchall():
        print(row)


# Base table: full-year reports with usable revenue split.
# Adjusted patient days scale inpatient days up by outpatient activity.
con.sql(f"""
create table base as
select
    f.*,
    patient_days * gross_patient_revenue / nullif(inpatient_revenue, 0) as adj_days,
    case when beds < 50 then '1 <50' when beds < 100 then '2 50-99'
         when beds < 200 then '3 100-199' when beds < 400 then '4 200-399'
         else '5 400+' end as bed_band,
    coalesce(blood_products_cost, 0) + coalesce(blood_processing_cost, 0) as blood_cost,
    s.linen_salaries,
    o.operating_room_cost
from wh.fct_hospital_year f
left join (
    select rpt_rec_num, sum(itm_val_num) as linen_salaries
    from {NMRC}
    where wksht_cd = 'A000000' and clmn_num = '00100' and substr(line_num, 1, 3) = '008'
    group by 1
) s using (rpt_rec_num)
left join (
    select rpt_rec_num, sum(itm_val_num) as operating_room_cost
    from {NMRC}
    where wksht_cd = 'A000000' and clmn_num = '00700' and substr(line_num, 1, 3) = '050'
    group by 1
) o using (rpt_rec_num)
where not is_partial_year
  and patient_days > 0
  and inpatient_revenue > 0
  and gross_patient_revenue >= inpatient_revenue
""")
con.sql("alter table base add column linen_ad double")
con.sql("update base set linen_ad = laundry_linen_cost / nullif(adj_days, 0)")
con.sql("create table last_year as select ccn, max(file_year) as ly from wh.fct_hospital_year group by 1")

# ---------------------------------------------------------------- linen
show("LINEN per adjusted patient day, 2022 (type, n, p10, median, p90)", """
select facility_type, count(*) filter (where linen_ad > 0),
       round(quantile_cont(linen_ad, 0.1) filter (where linen_ad > 0), 2),
       round(median(linen_ad) filter (where linen_ad > 0), 2),
       round(quantile_cont(linen_ad, 0.9) filter (where linen_ad > 0), 2)
from base where file_year = 2022 and facility_type in ('STH', 'CAH') group by 1""")

show("LINEN general acute 2022 by bed band (band, n, median)", """
select bed_band, count(*) filter (where linen_ad > 0), round(median(linen_ad) filter (where linen_ad > 0), 2)
from base where file_year = 2022 and facility_type = 'STH' group by 1 order by 1""")

show("LINEN in-house (salaries on line 8) vs contract only, general acute 2022 (in_house, n, median, p10, p90)", """
select coalesce(linen_salaries, 0) > 0, count(*), round(median(linen_ad), 2),
       round(quantile_cont(linen_ad, 0.1), 2), round(quantile_cont(linen_ad, 0.9), 2)
from base where file_year = 2022 and facility_type = 'STH' and linen_ad > 0 group by 1""")

show("LINEN in-house share by year, general acute (year, pct)", """
select file_year, round(100 * avg(case when coalesce(linen_salaries, 0) > 0 then 1 else 0 end), 0)
from base where facility_type = 'STH' and linen_ad > 0 group by 1 order by 1""")

show("LINEN stability, general acute (year-to-year correlation of log metric, between-hospital share of variance)", """
with x as (select ccn, file_year, ln(linen_ad) as l from base where facility_type = 'STH' and linen_ad > 0),
     p as (select a.l as l0, c.l as l1 from x a join x c on a.ccn = c.ccn and c.file_year = a.file_year + 1),
     m as (select ccn, avg(l) as ml from x group by 1 having count(*) >= 5)
select (select round(corr(l0, l1), 3) from p),
       round(var_pop(ml) / (select var_pop(l) from x join m using (ccn)), 3)
from m""")

show("LINEN exit comparison within bed band, general acute through 2021 (band, group, median, n)", """
select bed_band,
       case when ly <= 2021 and file_year > ly - 5 then 'stopped filing, final 5 years' else 'still filing in 2024' end,
       round(median(linen_ad) filter (where linen_ad > 0), 2), count(*)
from base join last_year using (ccn)
where facility_type = 'STH' and file_year <= 2021
  and (ly = 2024 or (ly <= 2021 and file_year > ly - 5))
group by 1, 2 order by 1, 2""")

# ---------------------------------------------------------------- blood
show("BLOOD coverage, general acute 2022 by bed band (band, n, pct reporting, median per discharge)", """
select bed_band, count(*), round(100 * avg(case when blood_cost > 0 then 1 else 0 end), 0),
       round(median(blood_cost / discharges) filter (where blood_cost > 0 and discharges > 0), 0)
from base where file_year = 2022 and facility_type = 'STH' group by 1 order by 1""")

show("BLOOD non-reporters with an operating room, general acute 2022 (reports_blood, n, pct with operating room cost)", """
select blood_cost > 0, count(*), round(100 * avg(case when coalesce(operating_room_cost, 0) > 0 then 1 else 0 end), 0)
from base where file_year = 2022 and facility_type = 'STH' group by 1""")

show("BLOOD by line used, general acute 2022 (line, n, median per discharge)", """
select case when blood_products_cost > 0 and coalesce(blood_processing_cost, 0) <= 0 then 'line 62 only'
            when blood_processing_cost > 0 and coalesce(blood_products_cost, 0) <= 0 then 'line 63 only'
            else 'both' end,
       count(*), round(median(blood_cost / discharges))
from base where file_year = 2022 and facility_type = 'STH' and blood_cost > 0 and discharges > 0 group by 1""")

show("BLOOD stability, general acute (year-to-year correlation of log cost per discharge)", """
with x as (select ccn, file_year, ln(blood_cost / discharges) as l from base
           where facility_type = 'STH' and blood_cost > 0 and discharges > 0)
select round(corr(a.l, c.l), 3) from x a join x c on a.ccn = c.ccn and c.file_year = a.file_year + 1""")

show("BLOOD total reported cost by year ($bn)", """
select file_year, round(sum(coalesce(blood_products_cost, 0) + coalesce(blood_processing_cost, 0)) / 1e9, 2)
from wh.fct_hospital_year group by 1 order by 1""")

# --------------------------------------------------------------- organs
# Worksheet D-4, one worksheet per transplant program. Layout from the form
# instructions (PRM 15-2 section 4028): line 61 col 1 total acquisition cost;
# line 62 col 2 total usable organs; Part IV col 1 living, col 2 deceased;
# line 73 purchased from procurement organizations; line 74 total acquired;
# line 75 transplanted; line 82 research; line 83 unusable.
# Worksheet codes matched to organs by co-occurrence with Worksheet A lines.
ORGANS = "('D4K0000','kidney'),('D4H0000','heart'),('D4L0000','liver'),('D4P0000','lung'),('D4N0000','pancreas'),('D4I0000','intestine'),('D4S0000','islet')"
con.sql(f"""
create table organ as
with d as (
    select rpt_rec_num, file_year, wksht_cd, line_num, clmn_num, itm_val_num as v
    from {NMRC}
    where wksht_cd like 'D4%'
      and line_num in ('06100','06200','07300','07400','07500','08200','08300')
)
select
    d.rpt_rec_num, d.file_year, o.organ,
    max(v) filter (where line_num = '06100' and clmn_num = '00100') as cost,
    max(v) filter (where line_num = '06200' and clmn_num = '00200') as usable,
    coalesce(sum(v) filter (where line_num = '07400' and clmn_num in ('00100','00200')), 0) as acquired,
    coalesce(sum(v) filter (where line_num = '07300' and clmn_num = '00200'), 0) as from_opo,
    coalesce(sum(v) filter (where line_num = '07500' and clmn_num in ('00100','00200')), 0) as transplanted,
    coalesce(sum(v) filter (where line_num = '08300' and clmn_num in ('00100','00200')), 0) as unusable
from d join (values {ORGANS}) o(wksht_cd, organ) using (wksht_cd)
group by all
""")

show("ORGANS 2022 (organ, programs, total usable, total transplanted, p10, median, p90 cost per usable organ)", """
select organ, count(*), round(sum(usable)), round(sum(transplanted)),
       round(quantile_cont(cost / usable, 0.1) filter (where cost > 0 and usable >= 10)),
       round(median(cost / usable) filter (where cost > 0 and usable >= 10)),
       round(quantile_cont(cost / usable, 0.9) filter (where cost > 0 and usable >= 10))
from organ where file_year = 2022 group by 1 order by 2 desc""")

show("KIDNEY trend (year, programs, median cost per usable organ, same on constant denominator, median cost per transplant)", """
select file_year, count(*), round(median(cost / usable)),
       round(median(cost / nullif(acquired - unusable, 0))),
       round(median(cost / nullif(transplanted, 0)) filter (where transplanted >= 10))
from organ where organ = 'kidney' and cost > 0 and usable >= 10 group by 1 order by 1""")

show("KIDNEY 2022 mix effects (corr of log cost per usable organ with: log volume, transplanted share, purchased share)", """
select round(corr(ln(cost / usable), ln(usable)), 3),
       round(corr(ln(cost / usable), transplanted / usable), 3),
       round(corr(ln(cost / usable), from_opo / nullif(acquired, 0)), 3)
from organ where organ = 'kidney' and file_year = 2022 and cost > 0 and usable >= 10""")

show("KIDNEY stability (year-to-year correlation of log cost per usable organ, pairs)", f"""
with x as (
    select r.prvdr_num as ccn, o.file_year, ln(cost / usable) as l
    from organ o join {RPT} r on r.rpt_rec_num = o.rpt_rec_num and r.file_year = o.file_year
    where organ = 'kidney' and cost > 0 and usable >= 10
)
select round(corr(a.l, c.l), 3), count(*) from x a join x c on a.ccn = c.ccn and c.file_year = a.file_year + 1""")
