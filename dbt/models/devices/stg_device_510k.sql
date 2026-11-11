-- FDA premarket notifications (510(k)), one row per cleared submission.
-- The public file lists decided submissions only.

select
    k_number,
    applicant,
    try_cast(decision_date as date)                               as decision_date,
    year(try_cast(decision_date as date))                         as decision_year,
    decision_code,
    clearance_type,
    nullif(advisory_committee, '')                                as advisory_committee,
    nullif(product_code, '')                                      as product_code
from read_parquet('{{ var("data_dir") }}/raw/devices/510k.parquet')
