-- Named fields pulled from the raw worksheets.
-- Which cells feed each field is data, in seeds/hcris_cells.csv.
-- Long format: one row per report, field and contributing cell.
--
-- Hospitals split a line into sublines (line 73 becomes 73.01, 73.02).
-- Where include_sublines is true, every subline of the seed line counts.

select
    n.rpt_rec_num,
    n.file_year,
    c.field,
    n.line_num,
    n.value
from {{ ref('stg_hcris_nmrc') }} n
join {{ ref('hcris_cells') }} c
  on  n.wksht_cd = c.wksht_cd
  and n.clmn_num = c.clmn_num
  and (
        n.line_num = c.line_num
        or (c.include_sublines and substr(n.line_num, 1, 3) = substr(c.line_num, 1, 3))
      )
