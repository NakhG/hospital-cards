-- Raw cost report numeric cells, all years. One row per worksheet cell.
-- Roughly 20 million rows per year, so this stays a view over Parquet.

select
    rpt_rec_num,
    file_year,
    wksht_cd,
    line_num,
    clmn_num,
    itm_val_num as value
from read_parquet('{{ var("data_dir") }}/raw/hcris/nmrc_*.parquet')
