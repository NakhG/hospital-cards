-- Supply spend per unit of activity, one row per hospital and year.
--
-- "Supply spend" here is the broad sense: supplies and implants, drugs and
-- pharmacy, laundry and linen, blood, and movable equipment. Each is direct
-- cost from Worksheet A column 7 (equipment from Worksheet A-7).
--
-- Units
--   adjusted_discharges  discharges scaled up by outpatient activity, using
--                        gross revenue over inpatient revenue
--   case_mix_index       estimated from Medicare inpatient discharges by DRG
--                        (int_case_mix); general acute hospitals only
--
-- Structural fields describe what a hospital cannot easily change. They are
-- what benchmark peers are matched on, so peers are comparable in kind and
-- the spending comparison is not circular.

select
    f.hospital_year_id,
    f.ccn,
    f.file_year,
    f.facility_type,
    f.is_partial_year,
    f.fy_end_date,

    -- activity
    f.discharges,
    f.patient_days,
    f.discharges * f.gross_patient_revenue / nullif(f.inpatient_revenue, 0)     as adjusted_discharges,
    f.patient_days * f.gross_patient_revenue / nullif(f.inpatient_revenue, 0)   as adjusted_patient_days,
    c.case_mix_index,
    c.medicare_drg_discharges,

    -- spend, dollars
    case when coalesce(f.central_supply_cost, f.med_supplies_cost, f.implant_cost) is null then null
         else coalesce(f.central_supply_cost, 0) + coalesce(f.med_supplies_cost, 0) + coalesce(f.implant_cost, 0)
    end                                                                         as supplies_implants_cost,
    f.implant_cost,
    case when coalesce(f.pharmacy_cost, f.drug_cost) is null then null
         else coalesce(f.pharmacy_cost, 0) + coalesce(f.drug_cost, 0)
    end                                                                         as drugs_cost,
    f.laundry_linen_cost                                                        as linen_cost,
    case when coalesce(f.blood_products_cost, f.blood_processing_cost) is null then null
         else coalesce(f.blood_products_cost, 0) + coalesce(f.blood_processing_cost, 0)
    end                                                                         as blood_cost,
    f.organ_acquisition_cost,
    f.movable_equip_begin                                                       as equipment_opening_balance,
    f.movable_equip_purchases                                                   as equipment_purchases,
    f.operating_expense,
    f.net_patient_revenue,
    f.medicaid_net_revenue,
    f.operating_income,

    -- structure, for peer matching
    f.beds,
    coalesce(f.resident_ftes, 0) / nullif(f.beds, 0)                            as residents_per_bed,
    f.outpatient_revenue / nullif(f.gross_patient_revenue, 0)                   as outpatient_share,
    f.medicaid_days / nullif(f.patient_days, 0)                                 as medicaid_day_share,
    f.rural_urban,
    f.state,

    -- context
    f.operating_income / nullif(f.net_patient_revenue, 0)                       as patient_services_margin,
    f.patient_days / nullif(f.bed_days_available, 0)                            as occupancy
from {{ ref('fct_hospital_year') }} f
left join {{ ref('int_case_mix') }} c
  on c.ccn = f.ccn and c.data_year = f.file_year
