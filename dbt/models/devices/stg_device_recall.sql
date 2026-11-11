-- FDA device recalls (openFDA bulk file), one row per recalled product.
-- A recall event (res_event_number) groups the products recalled together.
-- Dates are as published; product code, device class and specialty are FDA's own.

select
    res_event_number,
    product_res_number,
    recalling_firm,
    firm_fei_number,
    nullif(product_code, '')                                      as product_code,
    coalesce(k_numbers not in ('null', '[]'), false)
        or coalesce(pma_numbers not in ('null', '[]'), false)    as has_premarket_number,
    nullif(json_extract_string(k_numbers, '$[0]'), '')            as first_k_number,
    try_cast(event_date_initiated as date)                        as initiated_date,
    try_cast(event_date_posted as date)                           as posted_date,
    try_cast(event_date_terminated as date)                       as terminated_date,
    recall_status,
    nullif(root_cause_description, '')                            as root_cause,
    openfda_device_class                                          as device_class,
    openfda_device_name                                           as device_name
from read_parquet('{{ var("data_dir") }}/raw/devices/recall.parquet')
