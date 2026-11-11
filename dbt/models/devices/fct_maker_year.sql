-- One row per parent company and calendar year, 2003 to the last complete year,
-- for every company with at least one dated recall event.
--
-- Recall counts are by event start year. Class counts are only meaningful from
-- 2013 (see fct_maker_recall_event). Exposure and expected events come from
-- int_maker_panel_year; the standardized pair (events_std, expected_events)
-- leaves out events in an unknown specialty, which have no exposure to set
-- against them.
-- Duration: events old enough to have been followed for two years by the
-- file's last start date, and how many of those were terminated within two years.
-- Payments: Open Payments program years 2019 on. An entity belongs to a parent
-- if any of its names matches a seed pattern, else by its cleaned main name.

{{ config(materialized='table') }}

with ev as (
    select * from {{ ref('fct_maker_recall_event') }} where date_valid
),

bounds as (
    select max(initiated_year) - 1 as last_year, max(initiated_date) as last_date from ev
),

makers as (
    select parent, min(parent_source) as parent_source, min(seed_status) as seed_status from ev group by 1
),

spine as (
    select m.parent, m.parent_source, m.seed_status, y.range::int as year
    from makers m cross join bounds b cross join range(2003, b.last_year + 1) y
),

ev_year as (
    select parent, initiated_year as year,
        count(*)                                                       as events,
        count(*) filter (where recall_class = 1)                       as class1_events,
        count(*) filter (where recall_class = 2)                       as class2_events,
        count(*) filter (where class_known)                            as class_known_events,
        count(*) filter (where needs_premarket)                        as events_premarket,
        count(*) filter (where is_implant)                             as implant_events,
        count(*) filter (where initiated_date <= (select last_date from bounds) - interval 730 day) as followable_2y,
        count(*) filter (where initiated_date <= (select last_date from bounds) - interval 730 day
                           and is_terminated and days_to_termination <= 730)            as terminated_2y
    from ev
    group by 1, 2
),

std as (
    select parent, year,
        sum(clearances)                                                 as clearances,
        sum(exposure_10y)                                               as exposure_10y,
        sum(events_premarket) filter (where panel <> 'unknown')         as events_std,
        sum(class1_premarket) filter (where panel <> 'unknown')         as class1_std,
        sum(expected_events)                                            as expected_events,
        sum(expected_class1)                                            as expected_class1
    from {{ ref('int_maker_panel_year') }}
    group by 1, 2
),

entity_parent as (
    select e.entity_id,
           coalesce(min(f.parent) filter (where f.parent_source = 'seed'),
                    min(f.parent) filter (where e.name_slot = 'name_0')) as parent
    from {{ ref('stg_open_payments_entity') }} e
    join {{ ref('int_device_firm_parent') }} f on f.source = 'open_payments' and f.firm_name = e.entity_name
    group by 1
),

pay as (
    select p.parent, o.program_year as year,
        sum(o.general_amount)        as general_payments,
        sum(o.research_amount)       as research_payments,
        sum(o.ownership_amount)      as ownership_payments,
        sum(o.general_transactions_physician) as general_transactions_physician,
        count(distinct o.entity_id)  as payment_entities
    from {{ ref('stg_open_payments_entity_year') }} o
    join entity_parent p using (entity_id)
    group by 1, 2
)

select
    s.parent || '|' || s.year                       as maker_year_id,
    s.parent,
    s.parent_source,
    s.seed_status,
    s.year,
    s.year >= 2013                                  as class_complete,
    coalesce(e.events, 0)                           as events,
    coalesce(e.class1_events, 0)                    as class1_events,
    coalesce(e.class2_events, 0)                    as class2_events,
    coalesce(e.class_known_events, 0)               as class_known_events,
    coalesce(e.events_premarket, 0)                 as events_premarket,
    coalesce(e.implant_events, 0)                   as implant_events,
    coalesce(e.followable_2y, 0)                    as followable_2y,
    coalesce(e.terminated_2y, 0)                    as terminated_2y,
    coalesce(t.clearances, 0)                       as clearances,
    coalesce(t.exposure_10y, 0)                     as exposure_10y,
    coalesce(t.events_std, 0)                       as events_std,
    coalesce(t.class1_std, 0)                       as class1_std,
    coalesce(t.expected_events, 0)                  as expected_events,
    coalesce(t.expected_class1, 0)                  as expected_class1,
    p.general_payments,
    p.research_payments,
    p.ownership_payments,
    p.general_transactions_physician,
    p.payment_entities
from spine s
left join ev_year e using (parent, year)
left join std t using (parent, year)
left join pay p using (parent, year)
