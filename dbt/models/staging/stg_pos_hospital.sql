-- CMS Provider of Services file, hospitals. One row per provider number.
-- Carries Medicare participation and termination status.

select
    PRVDR_NUM                                        as ccn,
    FAC_NAME                                         as facility_name,
    PRVDR_CTGRY_CD                                   as provider_category_code,
    STATE_CD                                         as state,
    PGM_TRMNTN_CD                                    as termination_code,
    try_strptime(TRMNTN_EXPRTN_DT, '%Y%m%d')::date   as termination_date,
    try_strptime(ORGNL_PRTCPTN_DT, '%Y%m%d')::date   as original_participation_date
from read_csv(
    '{{ var("data_dir") }}/raw/provider/pos_hospital.csv',
    all_varchar = true
)
