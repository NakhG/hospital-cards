-- Worksheet A-7 Part I, movable equipment: beginning balance plus
-- acquisitions minus disposals must equal the ending balance.
-- Confirms the columns are read correctly. Any row returned is a failure.

select
    rpt_rec_num,
    ccn,
    file_year,
    movable_equip_begin,
    movable_equip_acquisitions,
    movable_equip_disposals,
    movable_equip_end
from {{ ref('int_hcris_report_fields') }}
where movable_equip_end is not null
  and abs(
        coalesce(movable_equip_begin, 0)
      + coalesce(movable_equip_acquisitions, 0)
      - coalesce(movable_equip_disposals, 0)
      - movable_equip_end
      ) > 1
