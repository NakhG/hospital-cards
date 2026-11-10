-- One row per hospital that has filed a cost report: is it still in
-- Medicare, and if not, when and how did it leave?
--
-- The provider file's code 01 means "merger, closure" and does not say
-- which. A code-01 exit is labeled a merger only where the ownership-change
-- file shows the hospital sold into a different provider number within a
-- year of its termination. That file starts in 2016, so earlier code-01
-- exits, and later ones with no such record, stay 'closure_or_merger'.

with hospitals as (
    select
        ccn,
        max(file_year)   as last_filed_year,
        max(fy_end_date) as last_report_end_date
    from {{ ref('fct_hospital_year') }}
    group by 1
),

sold_into_other as (
    select
        seller_ccn,
        min(effective_date)                      as merger_effective_date,
        arg_min(buyer_ccn, effective_date)       as merged_into_ccn
    from {{ ref('stg_hospital_chow') }}
    where seller_ccn is not null
      and buyer_ccn is not null
      and seller_ccn <> buyer_ccn
    group by 1
)

select
    h.ccn,
    h.last_filed_year,
    h.last_report_end_date,
    p.ccn is not null                             as in_provider_file,
    p.termination_code,
    c.termination_reason,
    p.termination_date,
    case
        when p.ccn is null then 'unknown'
        when c.exit_group = 'closure_or_merger'
             and m.seller_ccn is not null
             and abs(date_diff('day', m.merger_effective_date, p.termination_date)) <= 366
            then 'merger'
        else coalesce(c.exit_group, 'unknown')
    end                                           as exit_type,
    case
        when c.exit_group = 'closure_or_merger'
             and abs(date_diff('day', m.merger_effective_date, p.termination_date)) <= 366
            then m.merged_into_ccn
    end                                           as merged_into_ccn
from hospitals h
left join {{ ref('stg_pos_hospital') }} p on p.ccn = h.ccn
left join {{ ref('pos_termination_codes') }} c on c.termination_code = p.termination_code
left join sold_into_other m on m.seller_ccn = h.ccn
