-- FDA device enforcement reports, one row per product recall number.
-- The recall class (I, II, III) is published here, not on the recall record.

select
    recall_number                                                 as product_res_number,
    event_id                                                      as res_event_number,
    case classification when 'Class I' then 1 when 'Class II' then 2 when 'Class III' then 3 end as recall_class,
    status,
    try_strptime(recall_initiation_date, '%Y%m%d')::date          as initiated_date,
    try_strptime(termination_date, '%Y%m%d')::date                as terminated_date
from read_parquet('{{ var("data_dir") }}/raw/devices/enforcement.parquet')
