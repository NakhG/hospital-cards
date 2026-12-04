-- One row per hospital and cost report year.
--
-- A hospital can file several reports in a year (short periods, ownership
-- changes, amendments). This keeps the report covering the longest period,
-- breaking ties on the highest record number, and records how many existed.
--
-- Supply-chain costs come from the raw worksheets. The raw and summary files
-- are different CMS snapshots, so they are joined on provider and period,
-- with the record number noted only as a match-quality flag.

with summary as (
    select
        *,
        fy_end_date - fy_begin_date + 1 as period_days,
        count(*) over (partition by ccn, file_year) as reports_in_year,
        row_number() over (
            partition by ccn, file_year
            order by fy_end_date - fy_begin_date desc, cast(rpt_rec_num as bigint) desc
        ) as pick
    from {{ ref('stg_cost_report_summary') }}
),

raw_fields as (
    select
        *,
        row_number() over (
            partition by ccn, fy_begin_date, fy_end_date
            order by cast(rpt_rec_num as bigint) desc
        ) as pick
    from {{ ref('int_hcris_report_fields') }}
)

select
    s.ccn || '-' || s.file_year                as hospital_year_id,
    s.ccn,
    s.file_year,
    s.rpt_rec_num,
    s.hospital_name,
    s.city,
    s.state,
    s.zip_code,
    s.county,
    s.cbsa,
    s.rural_urban,
    s.facility_type,
    s.provider_type_code,
    s.control_type_code,
    s.fy_begin_date,
    s.fy_end_date,
    s.period_days,
    s.reports_in_year,
    s.period_days < 360                        as is_partial_year,

    s.beds,
    s.resident_ftes,
    s.bed_days_available,
    s.patient_days,
    s.medicare_days,
    s.medicaid_days,
    s.discharges,
    s.fte_employees,

    s.inpatient_revenue,
    s.outpatient_revenue,
    s.gross_patient_revenue,
    s.contractual_allowances,
    s.net_patient_revenue,
    s.operating_expense,
    s.operating_income,
    s.other_income,
    s.net_income,
    s.depreciation,
    s.total_costs,
    s.salaries,
    s.contract_labor,

    s.medicaid_net_revenue,
    s.medicaid_charges,
    s.charity_care_cost,
    s.bad_debt_expense,
    s.uncompensated_care_cost,

    s.cash,
    s.temporary_investments,
    s.accounts_receivable,
    s.ar_allowances,
    s.inventory,
    s.current_assets,
    s.fixed_assets,
    s.total_assets,
    s.accounts_payable,
    s.current_liabilities,
    s.long_term_liabilities,
    s.total_liabilities,
    s.fund_balance,

    s.medicare_drg_payments,
    s.medicare_outlier_payments,
    s.medicare_dsh_payments,
    s.medicare_ime_payments,
    s.dsh_percentage,
    s.cost_to_charge_ratio,

    r.laundry_linen_cost,
    r.central_supply_cost,
    r.pharmacy_cost,
    r.blood_products_cost,
    r.blood_processing_cost,
    r.med_supplies_cost,
    r.implant_cost,
    r.drug_cost,
    r.organ_acquisition_cost,

    -- spending composition (thesis T19)
    r.employee_benefits_cost,
    r.central_supply_salaries,
    r.pharmacy_salaries,
    r.wksht_a_total_cost,
    r.ag_nonsalary_cost,
    r.drug_line_salaries,

    r.movable_equip_begin,
    r.movable_equip_purchases,
    r.movable_equip_acquisitions,
    r.movable_equip_disposals,
    r.movable_equip_end,
    r.movable_equip_depreciation,
    r.movable_equip_lease_cost,
    r.movable_equip_balance_sheet,
    r.movable_equip_accum_depreciation,

    -- Medicare outpatient (OPPS) drug cost and payments, for the 2027 340B rule
    r.mcr_opps_drug_cost,
    r.mcr_opps_total_cost,
    r.mcr_opps_payment,

    r.has_home_office,
    r.home_office_number,
    r.home_office_name,
    r.home_office_state,

    r.rpt_rec_num is not null                  as has_raw_report,
    r.rpt_rec_num = s.rpt_rec_num              as raw_record_matches
from summary s
left join raw_fields r
  on  r.ccn = s.ccn
  and r.fy_begin_date = s.fy_begin_date
  and r.fy_end_date = s.fy_end_date
  and r.pick = 1
where s.pick = 1
