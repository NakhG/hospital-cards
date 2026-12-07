-- FDA MAUDE device adverse-event reports per product code and month received, from the openFDA count API.
-- kind 'serious' = death or injury reports; 'all' = every report. Top 500 product codes per month (no API key);
-- coverage per month is in raw/maude/maude_coverage.csv. Downloaded by ingest/fetch_maude_counts.py.

select
    kind,
    strptime(month || '-01', '%Y-%m-%d')::date as report_month,
    product_code,
    reports::integer                           as reports
from read_csv('{{ var("data_dir") }}/raw/maude/maude_counts.csv', all_varchar = true, header = true)
