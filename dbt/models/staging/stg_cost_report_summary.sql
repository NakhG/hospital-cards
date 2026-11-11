-- CMS Hospital Provider Cost Report summary file, all years stacked.
-- One row per filed report. file_year is the year in the CMS file name.

with src as (
    select *
    from read_csv(
        '{{ var("data_dir") }}/raw/cost_report_summary/cost_report_summary_*.csv',
        union_by_name = true,
        filename = true
    )
)

select
    cast(rpt_rec_num as varchar)                          as rpt_rec_num,
    cast(regexp_extract(filename, '(\d{4})\.csv$', 1) as integer) as file_year,
    "Provider CCN"                                        as ccn,
    "Hospital Name"                                       as hospital_name,
    "City"                                                as city,
    "State Code"                                          as state,
    "Zip Code"                                            as zip_code,
    "County"                                              as county,
    "Medicare CBSA Number"                                as cbsa,
    "Rural Versus Urban"                                  as rural_urban,
    "CCN Facility Type"                                   as facility_type,
    "Provider Type"                                       as provider_type_code,
    "Type of Control"                                     as control_type_code,
    "Fiscal Year Begin Date"                              as fy_begin_date,
    "Fiscal Year End Date"                                as fy_end_date,

    -- volume
    "Number of Beds"                                      as beds,
    "Number of Interns and Residents (FTE)"               as resident_ftes,
    "Total Bed Days Available"                            as bed_days_available,
    "Total Days (V + XVIII + XIX + Unknown)"              as patient_days,
    "Total Days Title XVIII"                              as medicare_days,
    "Total Days Title XIX"                                as medicaid_days,
    "Total Discharges (V + XVIII + XIX + Unknown)"        as discharges,
    "FTE - Employees on Payroll"                          as fte_employees,

    -- income statement
    "Inpatient Revenue"                                   as inpatient_revenue,
    "Outpatient Revenue"                                  as outpatient_revenue,
    "Total Patient Revenue"                               as gross_patient_revenue,
    "Less Contractual Allowance and Discounts on Patients' Accounts" as contractual_allowances,
    "Net Patient Revenue"                                 as net_patient_revenue,
    "Less Total Operating Expense"                        as operating_expense,
    "Net Income from Service to Patients"                 as operating_income,
    "Total Other Income"                                  as other_income,
    "Net Income"                                          as net_income,
    "Depreciation Cost"                                   as depreciation,
    "Total Costs"                                         as total_costs,
    "Total Salaries From Worksheet A"                     as salaries,
    "Contract Labor: Direct Patient Care"                 as contract_labor,

    -- uncompensated care
    "Net Revenue from Medicaid"                           as medicaid_net_revenue,
    "Medicaid Charges"                                    as medicaid_charges,
    "Cost of Charity Care"                                as charity_care_cost,
    "Total Bad Debt Expense"                              as bad_debt_expense,
    "Cost of Uncompensated Care"                          as uncompensated_care_cost,

    -- balance sheet
    "Cash on Hand and in Banks"                           as cash,
    "Temporary Investments"                               as temporary_investments,
    "Accounts Receivable"                                 as accounts_receivable,
    "Less: Allowances for Uncollectible Notes and Accounts Receivable" as ar_allowances,
    "Inventory"                                           as inventory,
    "Total Current Assets"                                as current_assets,
    "Major Movable Equipment"                             as major_movable_equipment,
    "Total Fixed Assets"                                  as fixed_assets,
    "Total Assets"                                        as total_assets,
    "Accounts Payable"                                    as accounts_payable,
    "Total Current Liabilities"                           as current_liabilities,
    "Total Long Term Liabilities"                         as long_term_liabilities,
    "Total Liabilities"                                   as total_liabilities,
    "Total Fund Balances"                                 as fund_balance,

    -- Medicare payment components
    "DRG Amounts Other Than Outlier Payments"             as medicare_drg_payments,
    "Outlier Payments For Discharges"                     as medicare_outlier_payments,
    "Disproportionate Share Adjustment"                   as medicare_dsh_payments,
    "Total IME Payment"                                   as medicare_ime_payments,
    "Allowable DSH Percentage"                            as dsh_percentage,
    "Cost To Charge Ratio"                                as cost_to_charge_ratio
from src
