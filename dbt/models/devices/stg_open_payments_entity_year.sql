-- Open Payments, payments grouped by reporting entity and program year.
-- Amounts are split by payment type (general, research, ownership), not by
-- recipient type; transaction counts are split by recipient type.
-- The file's "All" rows (every year together) are dropped.

select
    AMGPO_Making_Payment_ID                                       as entity_id,
    AMGPO_Making_Payment_Name                                     as entity_name,
    Program_Year::int                                             as program_year,
    Total_Amount_General::double                                  as general_amount,
    Total_Amount_Research::double                                 as research_amount,
    Total_Amount_Investment::double                               as ownership_amount,
    Trans_General::bigint                                         as general_transactions,
    Trans_General_Physician::bigint                               as general_transactions_physician,
    Trans_General_Teachinghospital::bigint                        as general_transactions_teaching_hospital
from read_parquet('{{ var("data_dir") }}/raw/devices/op_entity_summary.parquet')
where Program_Year <> 'All'
