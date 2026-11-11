-- FDA premarket approvals. Originals carry no supplement number; supplements
-- are changes to an approved device and are not counted as new product lines.

select
    pma_number,
    nullif(supplement_number, '')                                 as supplement_number,
    supplement_number is null or supplement_number = ''           as is_original,
    supplement_type,
    applicant,
    try_cast(decision_date as date)                               as decision_date,
    year(try_cast(decision_date as date))                         as decision_year,
    decision_code,
    nullif(advisory_committee, '')                                as advisory_committee,
    nullif(product_code, '')                                      as product_code
from read_parquet('{{ var("data_dir") }}/raw/devices/pma.parquet')
