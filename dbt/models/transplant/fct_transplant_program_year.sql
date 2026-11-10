-- One row per transplant program (hospital and organ) and cost report year.
--
-- Source: Worksheet D-4, one worksheet per Medicare-certified transplant
-- program. Layout from the form instructions (Provider Reimbursement Manual
-- 15-2, section 4028):
--   line 61 col 1   total organ acquisition cost
--   line 62 col 2   total usable organs (acquired, less unusable, less research from 2023)
--   line 63 col 2   Medicare usable organs
--   Part IV: col 1 living donors, col 2 deceased donors
--   line 70 excised here, 71 from transplant hospitals, 72 from other hospitals,
--   73 from organ procurement organizations, 74 total acquired, 75 transplanted,
--   82 research, 83 unusable
-- Line 75 always carries the total; its sublines (75.01 to 75.04, from late
-- 2022) are a breakdown and are not added again. Exact lines only.
--
-- Worksheet codes are matched to organs by the Worksheet A acquisition line
-- each accompanies (checked in probes/supply_probes.py).
--
-- The hospital report used is the one fct_hospital_year selected, matched on
-- provider and reporting period.

with organ_codes(wksht_cd, organ) as (
    values ('D4K0000', 'kidney'), ('D4H0000', 'heart'), ('D4L0000', 'liver'), ('D4P0000', 'lung'),
           ('D4N0000', 'pancreas'), ('D4I0000', 'intestine'), ('D4S0000', 'islet')
),

cells as (
    select n.rpt_rec_num, n.file_year, o.organ, n.line_num, n.clmn_num, n.value
    from {{ ref('stg_hcris_nmrc') }} n
    join organ_codes o using (wksht_cd)
    where n.line_num in ('06100', '06200', '06300', '07000', '07100', '07200', '07300',
                         '07400', '07500', '08200', '08300', '08400')
),

program as (
    select
        rpt_rec_num,
        file_year,
        organ,
        max(value) filter (where line_num = '06100' and clmn_num = '00100')                    as acquisition_cost,
        max(value) filter (where line_num = '06200' and clmn_num = '00200')                    as usable_organs,
        max(value) filter (where line_num = '06300' and clmn_num = '00200')                    as medicare_usable_organs,
        coalesce(sum(value) filter (where line_num = '07000' and clmn_num in ('00100', '00200')), 0) as excised_here,
        coalesce(sum(value) filter (where line_num in ('07100', '07200') and clmn_num in ('00100', '00200')), 0) as from_hospitals,
        coalesce(sum(value) filter (where line_num = '07300' and clmn_num = '00200'), 0)       as from_opo,
        coalesce(sum(value) filter (where line_num = '07400' and clmn_num in ('00100', '00200')), 0) as acquired,
        coalesce(sum(value) filter (where line_num = '07400' and clmn_num = '00100'), 0)       as acquired_living,
        coalesce(sum(value) filter (where line_num = '07500' and clmn_num in ('00100', '00200')), 0) as transplanted,
        coalesce(sum(value) filter (where line_num = '08200' and clmn_num in ('00100', '00200')), 0) as research,
        coalesce(sum(value) filter (where line_num = '08300' and clmn_num in ('00100', '00200')), 0) as unusable,
        coalesce(sum(value) filter (where line_num = '08400' and clmn_num in ('00100', '00200')), 0) as disposed
    from cells
    group by 1, 2, 3
),

chosen_report as (
    select h.hospital_year_id, h.ccn, h.file_year, h.facility_type, h.is_partial_year, h.beds,
           h.resident_ftes, h.state, r.rpt_rec_num,
           row_number() over (partition by h.hospital_year_id order by cast(r.rpt_rec_num as bigint) desc) as pick
    from {{ ref('fct_hospital_year') }} h
    join {{ ref('stg_hcris_rpt') }} r
      on r.ccn = h.ccn and r.fy_begin_date = h.fy_begin_date and r.fy_end_date = h.fy_end_date
)

select
    c.hospital_year_id || '-' || p.organ                         as program_year_id,
    c.hospital_year_id,
    c.ccn,
    c.file_year,
    p.organ,
    c.facility_type,
    c.is_partial_year,
    c.beds,
    coalesce(c.resident_ftes, 0) / nullif(c.beds, 0)             as residents_per_bed,
    c.state,
    p.acquisition_cost,
    p.usable_organs,
    p.medicare_usable_organs,
    p.excised_here,
    p.from_hospitals,
    p.from_opo,
    p.acquired,
    p.acquired_living,
    p.transplanted,
    p.research,
    p.unusable,
    p.disposed
from program p
join chosen_report c on c.rpt_rec_num = p.rpt_rec_num and c.pick = 1
