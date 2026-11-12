{{ config(materialized='table') }}

-- HRSA 340B covered entities that are hospitals, one row per Medicare provider
-- number (CCN), from the OPAIS covered entity daily export (ingest/fetch_340b.py).
--
-- Hospital entity types: DSH (disproportionate share), CAH (critical access),
-- SCH (sole community), RRC (rural referral), PED (children's), CAN (free-standing
-- cancer). A hospital registers a parent entry and child entries for outpatient
-- sites; all carry the same CCN. Participating means HRSA marks it participating
-- and it has no termination date, or one in the future. Contract pharmacies count distinct pharmacies
-- with no termination date, or one after the export date, across parent and
-- child entries. Contact names and phone numbers in the export are not loaded.

with ce as (
    select unnest(coveredEntities) as e
    from read_json(
        '{{ var("data_dir") }}/raw/340b/covered_entities.json',
        maximum_object_size = 500000000
    )
),

hosp as (
    select
        e.cmsCertificationNumber                    as ccn,
        e.id340B                                    as id_340b,
        e.entityType                                as entity_type,
        e.parentId340B is null                      as is_parent,
        upper(e.participating) = 'TRUE' and (e.terminationDate is null or e.terminationDate > current_date) as is_participating,
        e.participatingStartDate                    as start_date,
        e.terminationDate                           as termination_date,
        e.contractPharmacies                        as pharmacies
    from ce
    where e.entityType in ('DSH', 'CAH', 'SCH', 'RRC', 'PED', 'CAN')
      and e.cmsCertificationNumber is not null
),

pharm as (
    select h.ccn, count(distinct p.pharmacyId) as active_contract_pharmacies
    from hosp h, unnest(h.pharmacies) as t(p)
    where h.is_participating
      and (p.terminationDate is null or p.terminationDate > current_date)
    group by 1
)

select
    lpad(h.ccn, 6, '0')                                              as ccn,
    max(h.entity_type) filter (where h.is_parent)                    as entity_type,
    bool_or(h.is_participating and h.is_parent)                      as participating,
    min(h.start_date) filter (where h.is_parent and h.is_participating) as participating_since,
    count(*) filter (where not h.is_parent and h.is_participating)   as child_sites,
    coalesce(max(p.active_contract_pharmacies), 0)                   as active_contract_pharmacies
from hosp h
left join pharm p on p.ccn = h.ccn
group by 1
