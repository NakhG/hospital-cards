-- Organ procurement organizations and their federal performance tier.
-- From the CMS OPO Annual Public Aggregated Performance Report (ingest/fetch_opo.py).
-- Tiers are by data year: tier_2023 is the 2025 assessment, the latest published.
-- Tier 1 is the top quarter on both donation and transplant rates; tier 3 is below
-- the median on either, and tier 3 OPOs face decertification in the 2026 cycle.

select
    opo_code,
    opo_name,
    cast(tier_2019 as integer) as tier_2019,
    cast(tier_2020 as integer) as tier_2020,
    cast(tier_2021 as integer) as tier_2021,
    cast(tier_2022 as integer) as tier_2022,
    cast(tier_2023 as integer) as tier_2023,
    cast(donation_rate_2023 as double)   as donation_rate_2023,
    cast(transplant_rate_2023 as double) as transplant_rate_2023
from read_csv('{{ var("data_dir") }}/raw/opo/opo_tiers.csv', header = true, all_varchar = true)
