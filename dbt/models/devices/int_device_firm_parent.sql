-- Every distinct firm name in the four device sources, cleaned and mapped to a
-- parent company. Built once so recalls, clearances and payments agree.
--
-- A name takes the parent of the seed pattern it matches (minus the pattern's
-- exclusions; payments use only rows scoped "all"). A name no pattern matches
-- is its own parent, under its cleaned spelling. n_matches counts the seed rows
-- with different parents that claim the name; a test requires at most one.

{{ config(materialized='table') }}

with names as (
    select distinct 'recall' as source, recalling_firm as firm_name from {{ ref('stg_device_recall') }}
    union select distinct '510k', applicant from {{ ref('stg_device_510k') }}
    union select distinct 'pma', applicant from {{ ref('stg_device_pma') }}
    union select distinct 'open_payments', entity_name from {{ ref('stg_open_payments_entity') }}
),

cleaned as (
    select source, firm_name, {{ devices_clean_firm('firm_name') }} as clean_name
    from names
    where firm_name is not null
),

matches as (
    select c.source, c.firm_name, s.parent, s.status
    from cleaned c
    join {{ ref('manufacturer_parents') }} s
      on regexp_matches(c.clean_name || ' ', s.pattern)
     and not coalesce(regexp_matches(c.clean_name || ' ', nullif(s.exclude, '')), false)
     and (s.scope = 'all' or c.source <> 'open_payments')
),

per_name as (
    select source, firm_name, min(parent) as parent, min(status) as status, count(distinct parent) as n_matches
    from matches
    group by 1, 2
)

select
    c.source,
    c.firm_name,
    c.clean_name,
    coalesce(p.parent, nullif(c.clean_name, ''), upper(trim(c.firm_name))) as parent,
    case when p.parent is null then 'own name' else 'seed' end as parent_source,
    p.status                                            as seed_status,
    coalesce(p.n_matches, 0)                            as n_matches
from cleaned c
left join per_name p using (source, firm_name)
