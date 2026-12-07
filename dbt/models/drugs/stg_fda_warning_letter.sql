-- FDA warning-letter listing, all centers. Covers 2021 on only and is incomplete (see T25 amendment, DATA_QUIRKS).
-- Downloaded by ingest/fetch_fda_compliance.py.

select
    strptime(posted_date, '%m/%d/%Y')::date   as posted_date,
    strptime(issue_date, '%m/%d/%Y')::date    as issue_date,
    company_name,
    issuing_office,
    subject,
    regexp_matches(subject, 'Finished Pharmaceuticals|CGMP/Drugs|Drugs/Adulterated') as is_drug_cgmp
from read_csv('{{ var("data_dir") }}/raw/fda_compliance/warning_letters.csv', all_varchar = true, header = true)
