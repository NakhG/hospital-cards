-- One row per device recall event and product code among its recalled products, with the event's class,
-- start month and parent company. Feeds the T26 test (report surges before class I recalls).

{{ config(materialized='table') }}

select distinct
    r.product_code,
    e.res_event_number,
    e.recall_class,
    date_trunc('month', e.initiated_date)::date as initiated_month,
    e.initiated_date,
    e.parent,
    e.recalling_firm
from {{ ref('stg_device_recall') }} r
join {{ ref('fct_maker_recall_event') }} e using (res_event_number)
where r.product_code is not null
  and e.date_valid
