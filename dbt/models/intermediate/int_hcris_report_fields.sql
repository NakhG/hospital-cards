-- Raw-worksheet fields, one row per filed report, with the report's
-- provider and period so it can be joined without the record number.
-- Worksheet A values are column 7: direct cost before overhead allocation.

{% set fields = [
    'laundry_linen_cost', 'central_supply_cost', 'pharmacy_cost',
    'blood_products_cost', 'blood_processing_cost',
    'med_supplies_cost', 'implant_cost', 'drug_cost',
    'organ_acquisition_cost',
    'movable_equip_begin', 'movable_equip_purchases', 'movable_equip_acquisitions',
    'movable_equip_disposals', 'movable_equip_end',
    'movable_equip_depreciation', 'movable_equip_lease_cost',
    'movable_equip_balance_sheet', 'movable_equip_accum_depreciation',
    'net_patient_revenue_raw', 'net_income_raw',
    'mcr_opps_drug_cost', 'mcr_opps_total_cost', 'mcr_opps_payment',
    'employee_benefits_cost', 'central_supply_salaries', 'pharmacy_salaries', 'wksht_a_total_cost', 'ag_nonsalary_cost', 'drug_line_salaries'
] %}

select
    r.rpt_rec_num,
    r.file_year,
    r.ccn,
    r.fy_begin_date,
    r.fy_end_date,
    r.report_status_code,
    h.has_home_office,
    h.home_office_number,
    h.home_office_name,
    h.home_office_state
    {%- for f in fields %},
    sum(case when f.field = '{{ f }}' then f.value end) as {{ f }}
    {%- endfor %}
from {{ ref('stg_hcris_rpt') }} r
left join {{ ref('int_hcris_fields') }} f
  on f.rpt_rec_num = r.rpt_rec_num
left join {{ ref('int_hcris_home_office') }} h
  on h.rpt_rec_num = r.rpt_rec_num
group by all
