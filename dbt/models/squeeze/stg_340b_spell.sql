{{ config(materialized='table') }}

-- 340B participation spells for hospitals: one row per parent registration
-- (a hospital can re-register under a new 340B ID), with start and end dates.
-- Used to know whether a hospital was in the program in a given report year
-- (export/benchmark.py). An end date in the future counts as still participating.

select
    lpad(e.cmsCertificationNumber, 6, '0')      as ccn,
    e.id340B                                    as id_340b,
    e.entityType                                as entity_type,
    cast(e.participatingStartDate as date)      as start_date,
    cast(e.terminationDate as date)             as end_date
from (
    select unnest(coveredEntities) as e
    from read_json('{{ var("data_dir") }}/raw/340b/covered_entities.json', maximum_object_size = 500000000)
)
where e.entityType in ('DSH', 'CAH', 'SCH', 'RRC', 'PED', 'CAN')
  and e.parentId340B is null
  and e.cmsCertificationNumber is not null
  and e.participatingStartDate is not null
