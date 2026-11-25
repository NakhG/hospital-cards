{{ config(materialized='table') }}

-- AHRQ Compendium of U.S. Health Systems, 2023: hospital to health system, with
-- ownership (ingest/fetch_ahrq.py; files downloaded by hand from ahrq.gov).
--
-- Ownership codes, read from well-known member systems and confirmed against the
-- cost report's type of control (2023): 1 secular nonprofit (99.6% nonprofit
-- filers), 2 Catholic (100% nonprofit), 3 public (99% government), 4 other public
-- (all 14 government), 5 investor-owned (99% proprietary).

with h as (
    select * from read_csv('{{ var("data_dir") }}/raw/ahrq/chsp-hospital-linkage-2023.utf8.csv', all_varchar = true, header = true)
),
s as (
    select * from read_csv('{{ var("data_dir") }}/raw/ahrq/chsp-compendium-2023-rev.utf8.csv', all_varchar = true, header = true)
)

select
    lpad(h.ccn, 6, '0')                         as ccn,
    h.acutehosp_flag = '1'                      as is_acute,
    h.health_sys_id                             as ahrq_system_id,
    h.health_sys_name                           as ahrq_system_name,
    s.sys_ownership                             as ahrq_system_ownership_code,
    case s.sys_ownership when '1' then 'Nonprofit' when '2' then 'Catholic nonprofit'
         when '3' then 'Public' when '5' then 'Investor-owned' end as ahrq_system_ownership,
    case h.hos_ownership when '1' then 'Nonprofit' when '2' then 'Catholic nonprofit'
         when '3' then 'Public' when '4' then 'Public' when '5' then 'Investor-owned' end as ahrq_hospital_ownership
from h
left join s on s.health_sys_id = h.health_sys_id
where h.ccn is not null
qualify row_number() over (partition by lpad(h.ccn, 6, '0') order by h.acutehosp_flag desc, h.health_sys_id) = 1
