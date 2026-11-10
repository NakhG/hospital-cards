-- Worksheet A, column 7: every line and subline below line 118 must add up
-- to the subtotal on line 118. This is what makes it safe to sum sublines
-- when reading a cost center (see int_hcris_fields).
--
-- Returns reports that are off by more than 0.1% of the subtotal. A small
-- number of filings do not foot, so this warns on any and fails only if the
-- count suggests the line logic itself has broken.

{{ config(warn_if = '> 0', error_if = '> 1000') }}

with cells as (
    select rpt_rec_num, file_year, line_num, value
    from {{ ref('stg_hcris_nmrc') }}
    where wksht_cd = 'A000000'
      and clmn_num = '00700'
      and line_num <= '11800'
),

totals as (
    select
        rpt_rec_num,
        file_year,
        sum(value) filter (where line_num < '11800') as sum_of_lines,
        max(value) filter (where line_num = '11800') as subtotal
    from cells
    group by 1, 2
)

select *
from totals
where subtotal is not null
  and abs(coalesce(sum_of_lines, 0) - subtotal) > 0.001 * abs(subtotal)
