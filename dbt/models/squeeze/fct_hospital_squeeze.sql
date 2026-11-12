-- Inputs for the margin squeeze: one row per general acute hospital, its
-- latest full-year cost report from 2022 on.
--
-- Exposure to a scenario is computed downstream (export/export_squeeze.py and
-- the site) because the shock sizes are reader-set. Gaps against peers need
-- the Python benchmark, so they are added there too.
--
-- participates_340b, entity_type_340b and contract_pharmacies_340b come from HRSA's
-- covered entity export (stg_340b_hospital), as of the export date.
--
-- likely_340b_eligible (kept for comparison) is the statutory disproportionate-share test applied to
-- the cost report: nonprofit or government control and a DSH percentage above
-- 11.75%. HRSA's participation list could not be downloaded, so this is
-- eligibility, never confirmed participation.
--
-- is_current marks hospitals whose latest report is from the latest year in the
-- data. Older latest reports mostly belong to hospitals that closed or stopped
-- filing (their median margin is deeply negative), so the site uses current
-- rows only.

with ranked as (
    select
        f.*,
        row_number() over (partition by f.ccn order by f.fy_end_date desc, f.file_year desc) as rn
    from {{ ref('fct_hospital_year') }} f
    where f.facility_type = 'STH'
      and not f.is_partial_year
      and f.file_year >= 2022
)

select
    r.ccn,
    r.file_year,
    r.file_year = max(r.file_year) over ()                         as is_current,
    r.fy_end_date,
    r.hospital_name,
    r.city,
    r.state,
    r.rural_urban,
    r.beds,
    r.control_type_code,
    r.home_office_number,
    r.home_office_name,
    r.home_office_number is not null                              as in_system,
    s.case_mix_index,
    s.adjusted_discharges,

    r.net_patient_revenue,
    r.operating_income,
    r.other_income,
    r.operating_income / nullif(r.net_patient_revenue, 0)          as patient_services_margin,
    s.supplies_implants_cost,
    s.drugs_cost,
    r.medicaid_net_revenue,
    r.medicaid_net_revenue / nullif(r.net_patient_revenue, 0)      as medicaid_revenue_share,
    coalesce(r.medicaid_net_revenue > r.net_patient_revenue, false) as medicaid_implausible,
    r.dsh_percentage,
    coalesce(
        r.control_type_code in (1, 2, 8, 9, 10, 11, 12, 13) and r.dsh_percentage > 0.1175,
        false
    )                                                              as likely_340b_eligible,
    coalesce(b.participating, false)                               as participates_340b,
    case when b.participating then b.entity_type end               as entity_type_340b,
    case when b.participating then b.active_contract_pharmacies end as contract_pharmacies_340b,
    case when b.participating then cast(b.participating_since as date) end as participating_since_340b,
    cp.pbm_owned_share                                             as contract_pharmacies_pbm_share
from ranked r
join {{ ref('fct_supply_spend') }} s
  on s.hospital_year_id = r.hospital_year_id
left join {{ ref('stg_340b_hospital') }} b
  on b.ccn = r.ccn
left join (
    select ccn, avg(case when owner_type = 'insurer or PBM owned' then 1.0 else 0.0 end) as pbm_owned_share
    from {{ ref('stg_340b_contract_pharmacy') }}
    group by 1
) cp
  on cp.ccn = r.ccn
where r.rn = 1
