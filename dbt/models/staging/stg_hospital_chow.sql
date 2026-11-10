-- CMS Hospital Change of Ownership file. One row per ownership change
-- on or after 2016-01-01.

select
    "CCN - SELLER"                                        as seller_ccn,
    "CCN - BUYER"                                         as buyer_ccn,
    "ORGANIZATION NAME - SELLER"                          as seller_name,
    "ORGANIZATION NAME - BUYER"                           as buyer_name,
    "CHOW TYPE TEXT"                                      as chow_type,
    strptime("EFFECTIVE DATE", '%m/%d/%Y')::date          as effective_date
from read_csv(
    '{{ var("data_dir") }}/raw/provider/hospital_chow.csv',
    all_varchar = true,
    header = true
)
