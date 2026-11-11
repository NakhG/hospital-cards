-- FDA product code table: one row per product code.
-- review_panel is the advisory committee that reviews the code; it is the
-- specialty used throughout this domain, for recalls and clearances alike.
-- submission_type_id 1 = 510(k), 2 = PMA; other values are exempt or special.

select
    product_code,
    device_class,
    device_name,
    nullif(review_panel, '')                                      as review_panel,
    nullif(medical_specialty, '')                                 as medical_specialty,
    implant_flag = 'Y'                                            as is_implant,
    life_sustain_support_flag = 'Y'                               as is_life_sustaining,
    submission_type_id,
    submission_type_id in ('1', '2')                              as needs_premarket
from read_parquet('{{ var("data_dir") }}/raw/devices/classification.parquet')
