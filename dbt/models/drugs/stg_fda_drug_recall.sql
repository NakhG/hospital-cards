-- openFDA drug enforcement reports (recalls), one row per recall number, 2012 on.
-- Downloaded by ingest/fetch_fda_compliance.py.
-- is_injectable: the product is described as an injection, infusion or vial, or openFDA lists an injected route.
-- is_quality_reason: the recall is for how the product was made (sterility, particulates, contamination, endotoxin,
-- glass, CGMP), not for labeling, potency drift alone or a supplier's notice.

select
    recall_number,
    event_id,
    case classification when 'Class I' then 1 when 'Class II' then 2 when 'Class III' then 3 end as recall_class,
    status,
    recalling_firm,
    product_description,
    reason_for_recall,
    try_strptime(recall_initiation_date, '%Y%m%d')::date   as initiated_date,
    try_strptime(report_date, '%Y%m%d')::date              as report_date,
    openfda_generic_name,
    openfda_route,
    regexp_matches(lower(product_description || ' ' || coalesce(openfda_route, '')),
        'inject|infusion|intravenous|intramuscular|subcutaneous|intrathecal|epidural|\bvials?\b|for i\.?v\.?|\biv bag')
        and not regexp_matches(lower(product_description), 'ophthalmic|eye drop|nasal|oral|tablet|capsule|topical|cream|ointment')
                                                            as is_injectable,
    regexp_matches(lower(reason_for_recall),
        'steril|particulate|particle|contamina|microb|bacteri|fung|mold|endotoxin|pyrogen|glass|cgmp|good manufacturing|'
        || 'visible|foreign|crack|leak|container closure|integrity')
                                                            as is_quality_reason
from read_parquet('{{ var("data_dir") }}/raw/fda_compliance/drug_enforcement.parquet')
