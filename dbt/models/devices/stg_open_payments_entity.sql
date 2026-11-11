-- Open Payments reporting entities: one row per entity and name it reports
-- under (main name and up to five alternates).

unpivot (
    select
        AMGPO_Making_Payment_ID              as entity_id,
        AMGPO_Making_Payment_Name            as name_0,
        AMGPO_Making_Payment_Alternate_Name1 as name_1,
        AMGPO_Making_Payment_Alternate_Name2 as name_2,
        AMGPO_Making_Payment_Alternate_Name3 as name_3,
        AMGPO_Making_Payment_Alternate_Name4 as name_4,
        AMGPO_Making_Payment_Alternate_Name5 as name_5
    from read_parquet('{{ var("data_dir") }}/raw/devices/op_entity_profile.parquet')
)
on name_0, name_1, name_2, name_3, name_4, name_5
into name name_slot value entity_name
