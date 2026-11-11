-- Every one of the 50 companies with the most recall events since 2013 must be
-- named in the curated parent seed, so none of the largest makers is split
-- across spellings or left as a raw firm name. Ties broken by name.

with ranked as (
    select parent, min(parent_source) as parent_source, count(*) as events
    from {{ ref('fct_maker_recall_event') }}
    where date_valid and initiated_year >= 2013
    group by 1
    order by events desc, parent
    limit 50
)
select * from ranked where parent_source <> 'seed'
