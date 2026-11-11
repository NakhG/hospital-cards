-- Exposure and recall counts per parent company, specialty (review panel) and year.
--
-- Exposure: 510(k) clearances plus original PMA approvals decided in the ten
--   years before the year (y-10 to y-1). It counts product lines, so implant
--   makers with thousands of sizes are not swamped. Panel comes from FDA's
--   product code table, falling back to the submission's own advisory committee.
-- Events: recall events whose product code needs a 510(k) or PMA, so numerator
--   and denominator cover the same kind of product.
-- Expected events: exposure times the recall rate of every other established
--   company in the same panel and year (indirect standardization). Established
--   means 20 or more clearances and approvals in the prior ten years across all
--   panels: thousands of small applicants that never recall would otherwise set
--   the benchmark. The company itself is left out of its own benchmark.

{{ config(materialized='table') }}

with clear as (
    select f.parent, coalesce(c.review_panel, k.advisory_committee, 'unknown') as panel, k.decision_year as year
    from {{ ref('stg_device_510k') }} k
    join {{ ref('int_device_firm_parent') }} f on f.source = '510k' and f.firm_name = k.applicant
    left join {{ ref('stg_device_classification') }} c using (product_code)
    where k.decision_year is not null
    union all
    select f.parent, coalesce(c.review_panel, p.advisory_committee, 'unknown'), p.decision_year
    from {{ ref('stg_device_pma') }} p
    join {{ ref('int_device_firm_parent') }} f on f.source = 'pma' and f.firm_name = p.applicant
    left join {{ ref('stg_device_classification') }} c using (product_code)
    where p.is_original and p.decision_year is not null
),

clear_agg as (
    select parent, panel, year, count(*) as clearances from clear group by 1, 2, 3
),

ev as (
    select parent, review_panel as panel, initiated_year as year,
           count(*)                                          as events_premarket,
           count(*) filter (where recall_class = 1)          as class1_premarket
    from {{ ref('fct_maker_recall_event') }}
    where date_valid and needs_premarket
    group by 1, 2, 3
),

bounds as (
    select max(initiated_year) - 1 as last_year from {{ ref('fct_maker_recall_event') }} where date_valid
),

keys as (
    select parent, panel from clear_agg union select parent, panel from ev
),

spine as (
    select k.parent, k.panel, y.range::int as year
    from keys k
    cross join bounds b
    cross join range(1993, b.last_year + 1) y
),

rolled as (
    select s.parent, s.panel, s.year,
           coalesce(c.clearances, 0)                                         as clearances,
           coalesce(sum(c.clearances) over (partition by s.parent, s.panel order by s.year
                                            rows between 10 preceding and 1 preceding), 0) as exposure_10y,
           coalesce(e.events_premarket, 0)                                   as events_premarket,
           coalesce(e.class1_premarket, 0)                                   as class1_premarket
    from spine s
    left join clear_agg c using (parent, panel, year)
    left join ev e using (parent, panel, year)
),

kept as (
    select * from rolled
    where year >= 2003 and (exposure_10y > 0 or events_premarket > 0 or clearances > 0)
),

established as (
    select parent, year, sum(exposure_10y) >= 20 as is_established
    from kept
    group by 1, 2
),

flagged as (
    select k.*, e.is_established from kept k join established e using (parent, year)
),

totals as (
    select panel, year, sum(exposure_10y) as t_exposure, sum(events_premarket) as t_events, sum(class1_premarket) as t_class1
    from flagged
    where is_established
    group by 1, 2
)

select
    k.parent || '|' || k.panel || '|' || k.year                                      as maker_panel_year_id,
    k.*,
    -- an established company is taken out of its own benchmark; others were never in it
    k.exposure_10y * (t.t_events - case when k.is_established then k.events_premarket else 0 end)
        / nullif(t.t_exposure - case when k.is_established then k.exposure_10y else 0 end, 0) as expected_events,
    k.exposure_10y * (t.t_class1 - case when k.is_established then k.class1_premarket else 0 end)
        / nullif(t.t_exposure - case when k.is_established then k.exposure_10y else 0 end, 0) as expected_class1
from flagged k
left join totals t using (panel, year)
