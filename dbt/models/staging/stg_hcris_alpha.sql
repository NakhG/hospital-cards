-- Raw cost report text cells, all years. One row per worksheet cell.

select
    rpt_rec_num,
    file_year,
    wksht_cd,
    line_num,
    clmn_num,
    trim(itm_txt) as text_value
from read_parquet('{{ var("data_dir") }}/raw/hcris/alpha_*.parquet')
