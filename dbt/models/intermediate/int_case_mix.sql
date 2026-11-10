-- Estimated case mix index per hospital and calendar year.
--
-- CMS publishes Medicare inpatient discharges by hospital and DRG, but its
-- official case mix index sits in separate yearly rule files. This builds an
-- equivalent from the discharge data alone:
--
--   1. Each DRG's weight is its national average total payment per discharge
--      that year, across all hospitals. Averaging nationally removes each
--      hospital's own wage index and add-on payments.
--   2. A hospital's index is the average weight of its discharges, divided by
--      the national average weight. 1.0 is the national Medicare mix.
--
-- Limits: Medicare fee-for-service inpatients only; CMS suppresses DRGs with
-- fewer than 11 discharges at a hospital, so small hospitals are covered
-- partly or not at all. Critical access hospitals are not in the file.

with drg as (
    select
        "Rndrng_Prvdr_CCN"                          as ccn,
        cast(data_year as integer)                  as data_year,
        "DRG_Cd"                                    as drg,
        cast("Tot_Dschrgs" as double)               as discharges,
        cast("Avg_Tot_Pymt_Amt" as double)          as avg_payment
    from read_parquet('{{ var("data_dir") }}/raw/drg/drg_*.parquet')
    where try_cast("Tot_Dschrgs" as double) > 0
      and try_cast("Avg_Tot_Pymt_Amt" as double) > 0
),

weights as (
    select data_year, drg,
           sum(discharges * avg_payment) / sum(discharges) as drg_weight
    from drg
    group by 1, 2
),

national as (
    select d.data_year,
           sum(d.discharges * w.drg_weight) / sum(d.discharges) as mean_weight
    from drg d join weights w using (data_year, drg)
    group by 1
)

select
    d.ccn,
    d.data_year,
    sum(d.discharges)                                                     as medicare_drg_discharges,
    count(*)                                                              as drgs_reported,
    sum(d.discharges * w.drg_weight) / sum(d.discharges) / n.mean_weight  as case_mix_index
from drg d
join weights w using (data_year, drg)
join national n using (data_year)
group by d.ccn, d.data_year, n.mean_weight
