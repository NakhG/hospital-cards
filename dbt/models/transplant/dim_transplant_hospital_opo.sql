-- Which organ procurement organization serves each transplant hospital.
--
-- CMS assigns every county to one OPO's donation service area. A hospital is
-- matched through the county it reports on its cost report (the most common
-- non-blank value across years), corrected by seeds/county_aliases.csv and
-- seeds/hospital_county_overrides.csv where the filed county is misspelled or wrong. Counties under a waiver can be served by a
-- different OPO for some hospitals; those exceptions are not modeled.

with hospital_county as (
    select ccn, any_value(state) as state,
           mode({{ normalize_county('county') }}) as county_key
    from {{ ref('fct_hospital_year') }}
    where ccn in (select distinct ccn from {{ ref('fct_transplant_program_year') }})
      and county is not null and trim(county) <> ''
    group by ccn
),

dsa as (
    select s.state, {{ normalize_county('c.county') }} as county_key, c.opo_code
    from read_csv('{{ var("data_dir") }}/raw/opo/opo_dsa_counties.csv', header = true, all_varchar = true) c
    join {{ ref('us_states') }} s on s.state_name = c.state
),

resolved as (
    select h.ccn, h.state,
           coalesce(o.county_key, a.county_key, h.county_key) as county_key
    from hospital_county h
    left join {{ ref('hospital_county_overrides') }} o on o.ccn = h.ccn
    left join {{ ref('county_aliases') }} a on a.state = h.state and a.county_key_filed = h.county_key
)

select
    t.ccn,
    h.state,
    h.county_key,
    d.opo_code,
    o.opo_name,
    o.tier_2023 as opo_tier
from (select distinct ccn from {{ ref('fct_transplant_program_year') }}) t
left join resolved h using (ccn)
left join dsa d on d.state = h.state and d.county_key = h.county_key
left join {{ ref('stg_opo') }} o using (opo_code)
