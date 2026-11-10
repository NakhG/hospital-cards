-- Reconciliation: where the raw file and the CMS summary file hold the same
-- report record, values read from the raw worksheets must equal the values
-- CMS published. Any row returned is a failure.

select
    s.rpt_rec_num,
    s.ccn,
    s.file_year,
    s.net_income,
    r.net_income_raw,
    s.net_patient_revenue,
    r.net_patient_revenue_raw,
    s.major_movable_equipment,
    r.movable_equip_balance_sheet
from {{ ref('stg_cost_report_summary') }} s
join {{ ref('int_hcris_report_fields') }} r
  on r.rpt_rec_num = s.rpt_rec_num
where s.net_income is distinct from r.net_income_raw
   or s.net_patient_revenue is distinct from r.net_patient_revenue_raw
   or s.major_movable_equipment is distinct from r.movable_equip_balance_sheet
