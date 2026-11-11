-- Device recall events: the event fact keeps every event and product in the
-- bulk file, and the bulk file holds as many records as FDA's download index
-- says it should (recorded in sources/manifest.json at download time).

with fact as (
    select count(*) as events, sum(n_products) as products from {{ ref('fct_maker_recall_event') }}
),
raw as (
    select count(distinct res_event_number) as events, count(*) as products
    from read_parquet('{{ var("data_dir") }}/raw/devices/recall.parquet')
),
stated as (
    select "devices/device-recall.json.zip".records_stated_by_fda::bigint as products
    from read_json_auto('../sources/manifest.json')
)
select 'events' as what, fact.events as fact, raw.events as raw from fact, raw where fact.events <> raw.events
union all
select 'products', fact.products, raw.products from fact, raw where fact.products <> raw.products
union all
select 'fda index', raw.products, stated.products from raw, stated where raw.products <> stated.products
