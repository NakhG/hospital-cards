-- Raw cost report header table, all years. One row per filed report.

select
    rpt_rec_num,
    file_year,
    prvdr_num                              as ccn,
    rpt_stus_cd                            as report_status_code,
    strptime(fy_bgn_dt, '%m/%d/%Y')::date  as fy_begin_date,
    strptime(fy_end_dt, '%m/%d/%Y')::date  as fy_end_date,
    strptime(proc_dt, '%m/%d/%Y')::date    as processed_date
from read_parquet('{{ var("data_dir") }}/raw/hcris/rpt_*.parquet')
