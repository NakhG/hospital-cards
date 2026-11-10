-- Home office (parent organization) details from Worksheet S-2 Part I,
-- lines 140 to 143. One row per filed report that answered line 140.
--
-- home_office_number is the identifier CMS assigns to a chain's home office.
-- It is typed by the filer, so it is cleaned: upper case, punctuation and
-- spaces removed, and the letter O read as zero after the two-letter prefix.
-- home_office_name is free text and is kept as filed.

with cells as (
    select rpt_rec_num, line_num, clmn_num, text_value
    from {{ ref('stg_hcris_alpha') }}
    where wksht_cd = 'S200001'
      and line_num in ('14000', '14100', '14300')
),

pivoted as (
    select
        rpt_rec_num,
        max(case when line_num = '14000' and clmn_num = '00100' then upper(text_value) end) as home_office_flag,
        max(case when line_num = '14000' and clmn_num = '00200' then text_value end)        as home_office_number_filed,
        max(case when line_num = '14100' and clmn_num = '00100' then text_value end)        as home_office_name,
        max(case when line_num = '14300' and clmn_num = '00100' then text_value end)        as home_office_city,
        max(case when line_num = '14300' and clmn_num = '00200' then upper(text_value) end) as home_office_state
    from cells
    group by 1
),

cleaned as (
    select
        *,
        regexp_replace(upper(home_office_number_filed), '[^A-Z0-9]', '', 'g') as n
    from pivoted
)

select
    rpt_rec_num,
    home_office_flag = 'Y'                                  as has_home_office,
    home_office_number_filed,
    case
        when n is null or n = '' then null
        else substr(n, 1, 2) || replace(substr(n, 3), 'O', '0')
    end                                                     as home_office_number,
    nullif(home_office_name, '')                            as home_office_name,
    nullif(home_office_city, '')                            as home_office_city,
    nullif(home_office_state, '')                           as home_office_state
from cleaned
