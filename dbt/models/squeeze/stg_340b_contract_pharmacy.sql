{{ config(materialized='table') }}

-- Active 340B contract pharmacy arrangements of participating hospitals, one row
-- per hospital (CCN) and pharmacy, with the pharmacy's parent company matched by
-- name pattern (seed pharmacy_parents; rows marked "from memory" need a source
-- before publication). Unmatched names are "Other": independents, hospital-owned
-- and smaller chains.

with ce as (
    select unnest(coveredEntities) as e
    from read_json('{{ var("data_dir") }}/raw/340b/covered_entities.json', maximum_object_size = 500000000)
),

arr as (
    select distinct
        lpad(e.cmsCertificationNumber, 6, '0') as ccn,
        p.pharmacyId                           as pharmacy_id,
        upper(p.name)                          as pharmacy_name
    from (select e, unnest(e.contractPharmacies) as p from ce
          where e.entityType in ('DSH', 'CAH', 'SCH', 'RRC', 'PED', 'CAN')
            and upper(e.participating) = 'TRUE'
            and (e.terminationDate is null or e.terminationDate > current_date)
            and e.cmsCertificationNumber is not null)
    where p.terminationDate is null or p.terminationDate > current_date
)

select
    a.ccn,
    a.pharmacy_id,
    a.pharmacy_name,
    coalesce(min(s.parent), 'Other')     as parent,
    coalesce(min(s.owner_type), 'other') as owner_type
from arr a
left join {{ ref('pharmacy_parents') }} s
  on regexp_matches(a.pharmacy_name, s.pattern)
group by 1, 2, 3
