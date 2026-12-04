-- CMS Monthly Enrollment by Plan: one row per contract, plan and month, December 2019 on.
-- Covers Medicare Advantage, cost plans, PACE and stand-alone Part D (drug) plans.
-- Enrollment under 11 is shown as "*" by CMS and comes through as null.
-- Downloaded by ingest/fetch_ma_enrollment.py.

select
    strptime(regexp_extract(filename, '(\d{4}-\d{2})\.csv$', 1) || '-01', '%Y-%m-%d')::date as report_month,
    "Contract Number"                                       as contract_id,
    nullif("Plan ID", '')                                   as plan_id,
    "Organization Type"                                     as organization_type,
    "Plan Type"                                             as plan_type,
    "Offers Part D" = 'Yes'                                 as offers_part_d,
    "Organization Name"                                     as organization_name,
    "Organization Marketing Name"                           as organization_marketing_name,
    "Plan Name"                                             as plan_name,
    "Parent Organization"                                   as parent_organization,
    try_strptime("Contract Effective Date", '%m/%d/%Y')::date as contract_effective_date,
    try_cast("Enrollment" as integer)                       as enrollment,
    -- Medicare Advantage: plans that replace traditional Medicare (not stand-alone drug plans,
    -- not cost or PACE plans). Employer group plans are included; CMS labels them by plan type.
    "Organization Type" in ('Local CCP', 'Regional CCP', 'PFFS', 'MSA', 'Employer/Union Only Direct Contract Local CCP',
                            'Employer/Union Only Direct Contract PFFS')
                                                            as is_medicare_advantage,
    "Organization Type" like '%PDP%'                        as is_standalone_pdp
from read_csv(
    '{{ var("data_dir") }}/raw/ma_enrollment/csv/*.csv',
    all_varchar = true,
    header = true,
    filename = true
)
