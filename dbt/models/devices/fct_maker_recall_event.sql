-- One row per FDA device recall event (all 22,706 or so in the bulk file,
-- none dropped), with the recalling firm's parent company.
--
-- Class: the most serious class among the event's products that link to an
--   enforcement report. Coverage is complete from 2013; earlier events mostly
--   have no class (class_known false).
-- Product code: the event's most common code, ties to the alphabetically first.
--   Device class, review panel (the specialty) and the premarket requirement
--   come from FDA's product code table for that code.
-- needs_premarket: any product in the event has a code that requires a 510(k)
--   or PMA. Rates per clearance count only these events, so the numerator
--   covers the same kind of product as the denominator.
-- Terminated: every product in the event is terminated; the date is the last one.
-- Root cause: the most common cause among the event's products, ties first.
-- date_valid: start date present and between 2002 and the file date. Events
--   outside it stay in the table and are left out of yearly counts.

{{ config(materialized='table') }}

with r as (
    select r.*, f.parent, f.parent_source, f.seed_status, f.clean_name
    from {{ ref('stg_device_recall') }} r
    left join {{ ref('int_device_firm_parent') }} f
      on f.source = 'recall' and f.firm_name = r.recalling_firm
),

cls as (
    select r.res_event_number, min(e.recall_class) as recall_class, count(e.product_res_number) as linked_products
    from r
    left join {{ ref('stg_device_enforcement') }} e using (product_res_number)
    group by 1
),

code_rank as (
    select res_event_number, product_code,
           row_number() over (partition by res_event_number order by count(*) desc, product_code) as k
    from r
    where product_code is not null
    group by 1, 2
),

cause_rank as (
    select res_event_number, root_cause,
           row_number() over (partition by res_event_number order by count(*) desc, root_cause) as k
    from r
    where root_cause is not null
    group by 1, 2
),

ev as (
    select
        r.res_event_number,
        min(r.recalling_firm)                       as recalling_firm,
        coalesce(min(r.parent), 'Firm not named')   as parent,
        min(r.parent_source)                        as parent_source,
        min(r.seed_status)                          as seed_status,
        min(r.initiated_date)                       as initiated_date,
        min(r.posted_date)                          as posted_date,
        bool_and(r.recall_status = 'Terminated')    as all_terminated,
        max(r.terminated_date)                      as last_terminated_date,
        min(r.recall_status)                        as recall_status,
        count(*)                                    as n_products,
        bool_or(r.has_premarket_number)             as has_premarket_number,
        bool_or(coalesce(c.needs_premarket, false)) as needs_premarket
    from r
    left join {{ ref('stg_device_classification') }} c using (product_code)
    group by 1
)

select
    ev.res_event_number,
    ev.recalling_firm,
    ev.parent,
    ev.parent_source,
    ev.seed_status,
    ev.initiated_date,
    year(ev.initiated_date)                                         as initiated_year,
    ev.posted_date,
    case when ev.all_terminated then ev.last_terminated_date end    as terminated_date,
    ev.recall_status,
    ev.all_terminated                                               as is_terminated,
    case when ev.all_terminated
         then date_diff('day', ev.initiated_date, ev.last_terminated_date) end as days_to_termination,
    coalesce(ev.initiated_date between date '2002-01-01' and current_date, false) as date_valid,
    cls.recall_class,
    cls.recall_class is not null                                    as class_known,
    cls.linked_products,
    ev.n_products,
    pc.product_code,
    cc.device_class,
    cc.device_name,
    coalesce(cc.review_panel, 'unknown')                            as review_panel,
    cc.is_implant,
    ev.needs_premarket,
    ev.has_premarket_number,
    coalesce(rc.root_cause, 'Not stated')                           as root_cause
from ev
join cls using (res_event_number)
left join code_rank pc on pc.res_event_number = ev.res_event_number and pc.k = 1
left join {{ ref('stg_device_classification') }} cc on cc.product_code = pc.product_code
left join cause_rank rc on rc.res_event_number = ev.res_event_number and rc.k = 1
