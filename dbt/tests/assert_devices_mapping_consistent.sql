-- A firm spelling that appears in more than one source must map to the same
-- parent in each, except where a seed row is scoped to FDA files only.

select clean_name, list(distinct source) as sources, list(distinct parent) as parents
from {{ ref('int_device_firm_parent') }}
where clean_name not in (
    select clean_name from {{ ref('int_device_firm_parent') }} f
    join {{ ref('manufacturer_parents') }} s on regexp_matches(f.clean_name || ' ', s.pattern) and s.scope <> 'all'
)
group by 1
having count(distinct parent) > 1
