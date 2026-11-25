-- Specialty programs that raise supply or drug spend for reasons a hospital does not
-- choose year to year: one row per general acute hospital and report year.
-- Used as extra peer-matching features (export/benchmark.py), so peers share these
-- programs. None of them is the spending being compared.
--
--   p_*            CMS Provider of Services file, service codes 1, 2 or 3 (provided by
--                  staff, under arrangement, or both). Current snapshot, applied to
--                  every year: the file is not historical.
--   onc_share      oncology MS-DRGs / all Medicare inpatient discharges (same file,
--                  same year, so Medicare Advantage penetration cancels)
--   implant_share  implant-heavy MS-DRGs (joint replacement, spinal fusion, cardiac
--                  devices, stents, valve replacement) / all Medicare discharges
--   rad_share      radiation therapy direct cost (Worksheet A line 55, column 7) /
--                  total costs
--   tx_per_1k      organs transplanted (Worksheet D-4) per 1,000 discharges
-- Missing measures are 0 (no program, or no Medicare inpatient file for the year).
-- Tested in probes/program_probe.py.

with pos as (
    select
        PRVDR_NUM as ccn,
        coalesce(CHMTHRPY_SRVC_CD in ('1', '2', '3'), false)            as p_chemo,
        coalesce(BURN_CARE_UNIT_SRVC_CD in ('1', '2', '3'), false)      as p_burn,
        coalesce(OPEN_HRT_SRGRY_SRVC_CD in ('1', '2', '3'), false)      as p_open_heart,
        coalesce(SHCK_TRMA_SRVC_CD in ('1', '2', '3'), false)           as p_trauma,
        coalesce(MDCR_TRNSPLNT_CNTR_SRVC_CD in ('1', '2', '3'), false)  as p_transplant_center
    from read_csv('{{ var("data_dir") }}/raw/provider/pos_hospital.csv', all_varchar = true)
),

drg as (
    select
        lpad(Rndrng_Prvdr_CCN, 6, '0') as ccn,
        data_year,
        sum(cast(Tot_Dschrgs as double)) filter (where cast(DRG_Cd as int) in (
            14, 16, 17, 54, 55, 180, 181, 182, 374, 375, 376, 435, 436, 437, 542, 543, 544, 597, 598, 599,
            656, 657, 658, 686, 687, 688, 722, 723, 724, 754, 755, 756,
            820, 821, 822, 823, 824, 825, 826, 827, 828, 829, 830,
            834, 835, 836, 837, 838, 839, 840, 841, 842, 843, 844, 845, 846, 847, 848, 849))
            / sum(cast(Tot_Dschrgs as double))                       as onc_share,
        sum(cast(Tot_Dschrgs as double)) filter (where cast(DRG_Cd as int) in (
            221, 222, 223, 224, 225, 226, 227, 242, 243, 244, 246, 247, 248, 249, 250, 251,
            266, 267, 268, 269, 453, 454, 455, 456, 457, 458, 459, 460, 469, 470, 471, 472, 473, 521, 522))
            / sum(cast(Tot_Dschrgs as double))                       as implant_share
    from read_parquet('{{ var("data_dir") }}/raw/drg/drg_*.parquet')
    where try_cast(Tot_Dschrgs as double) > 0 and try_cast(DRG_Cd as int) is not null
    group by 1, 2
),

rad as (
    select r.ccn, r.file_year, sum(n.value) as rad_cost
    from {{ ref('stg_hcris_nmrc') }} n
    join {{ ref('stg_hcris_rpt') }} r using (rpt_rec_num, file_year)
    where n.wksht_cd = 'A000000' and n.line_num like '055%' and n.clmn_num = '00700'
    group by 1, 2
),

tx as (
    select ccn, file_year, sum(transplanted) as transplanted
    from {{ ref('fct_transplant_program_year') }}
    group by 1, 2
)

select
    f.hospital_year_id,
    f.ccn,
    f.file_year,
    coalesce(pos.p_chemo, false)              as p_chemo,
    coalesce(pos.p_burn, false)               as p_burn,
    coalesce(pos.p_open_heart, false)         as p_open_heart,
    coalesce(pos.p_trauma, false)             as p_trauma,
    coalesce(pos.p_transplant_center, false)  as p_transplant_center,
    coalesce(drg.onc_share, 0)                as onc_share,
    coalesce(drg.implant_share, 0)            as implant_share,
    coalesce(rad.rad_cost, 0) / nullif(f.total_costs, 0)                as rad_share,
    1000 * coalesce(tx.transplanted, 0) / nullif(f.discharges, 0)       as tx_per_1k
from {{ ref('fct_hospital_year') }} f
left join pos on pos.ccn = f.ccn
left join drg on drg.ccn = f.ccn and drg.data_year = f.file_year
left join rad on rad.ccn = f.ccn and rad.file_year = f.file_year
left join tx on tx.ccn = f.ccn and tx.file_year = f.file_year
where f.facility_type = 'STH'
