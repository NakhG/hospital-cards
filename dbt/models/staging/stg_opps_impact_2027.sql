-- CMS hospital-level impact file, CY2027 OPPS final rule (CMS-1850-FC).
-- One row per provider: estimated CY2026 and CY2027 Medicare outpatient payments,
-- program and beneficiary, for the services CMS can simulate. Children's and
-- cancer hospitals are not in the file. Fetched by ingest/fetch_opps_impact.py.

select
    "Provider Number"                                          as ccn,
    "Provider Name"                                            as provider_name,
    "Rural Sole Community and Essential Access Hospitals" = 1  as rural_sch_or_eah,
    "Teaching Hospitals"                                       as teaching,
    "Post Reclassification Wage Index"                         as wage_index,
    "Estimated 2026 OPPS Payment"                              as opps_payment_2026,
    "Estimated 2027 OPPS Payment"                              as opps_payment_2027,
    "Estimated 2027 Outlier Payment"                           as opps_outlier_2027
from read_csv(
    '{{ var("data_dir") }}/raw/opps_impact/opps_impact_2027.csv',
    header = true,
    types = {'Provider Number': 'VARCHAR'}
)
where "CMHC" = 'N'
