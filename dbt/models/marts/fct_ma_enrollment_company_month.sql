-- Medicare Advantage enrollment by listed parent company and month, from CMS Monthly Enrollment by Plan.
-- Medicare Advantage here means local and regional coordinated care plans (HMO, PPO, SNP), private fee-for-service
-- and medical savings account plans, including employer group plans; it excludes stand-alone Part D drug plans,
-- cost plans and PACE. Joint-venture parents (for example Allina Health and Aetna) are left out.

with plan as (
    select * from {{ ref('stg_ma_enrollment_plan') }}
),

company as (
    select * from {{ ref('ma_parent_company') }}
)

select
    plan.report_month,
    company.ticker,
    company.company,
    sum(plan.enrollment) filter (where plan.is_medicare_advantage)              as ma_enrollment,
    sum(plan.enrollment) filter (where plan.is_medicare_advantage
                                   and plan.plan_id like '8%')                  as ma_employer_group_enrollment,
    sum(plan.enrollment) filter (where plan.is_standalone_pdp)                  as pdp_enrollment,
    count(*) filter (where plan.is_medicare_advantage and plan.enrollment is null) as ma_plans_suppressed
from plan
inner join company using (parent_organization)
group by 1, 2, 3
