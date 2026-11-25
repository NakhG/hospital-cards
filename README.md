# healthcare-side-projects

Public-data models of US hospital finances and supply costs, built on a laptop with DuckDB and dbt. Working repo; see `SCOPING.md` for the plan.

## Layout

| Path | What it holds |
|---|---|
| `sources/registry.yml` | Every dataset in scope, its official location and its review status |
| `sources/manifest.json` | Each file actually fetched: URL, size, sha256, dates |
| `sources/find_cms.py` | Keyword search over the CMS data catalog |
| `ingest/fetch.py` | Downloads the data and converts raw files to Parquet |
| `dbt/` | Models, tests and the seed mapping fields to cost report cells |
| `spike/` | The first one-year proof of the cost report load |
| `probes/` | Read-only analysis scripts behind the findings in `SCOPING.md` |
| `metrics/` | Card metric definitions in Apache Ossie format, the pinned schema, and the compiler that generates the dbt model |
| `export/` | Writes the JSON files the site reads |
| `site/` | The static site: one HTML page, one stylesheet, `app.js` (home and hospital cards), `lib.js` (shared helpers and scenario state), and a module per section in `site/sections/` |
| `build.sh` | Metric check, dbt build and site data export in one command |

Data, the DuckDB file and the Python environment live outside the repo in `HC_DATA_DIR`.

## Setup

Requires Python 3.11 or later.

```bash
export HC_DATA_DIR="$HOME/hc-data"
python -m venv "$HC_DATA_DIR/.venv"
"$HC_DATA_DIR/.venv/Scripts/python" -m pip install -r requirements.txt
```

On macOS or Linux the interpreter is at `.venv/bin/python`.

## Refresh

```bash
python ingest/fetch.py summary
python ingest/fetch.py hcris 2011 2024
python ingest/fetch.py provider
python ingest/fetch.py drg
python ingest/fetch_opo.py
python ingest/fetch_340b.py   # needs: python -m playwright install chromium
python ingest/fetch_opo_cost.py
python ingest/fetch_ahrq.py   # after downloading two files by hand; see the script
python metrics/compile.py
cd dbt && dbt build --profiles-dir .
```

`dbt build` loads the seed, builds the models and runs the tests, including a reconciliation of raw worksheet values against the figures CMS publishes.

After adding or changing columns in a seed, run `dbt build --profiles-dir . --full-refresh`.

## Site

```bash
HC_DATA_DIR="$HOME/hc-data" ./build.sh
"$HC_DATA_DIR/.venv/Scripts/python" -m http.server 8765 --directory site
```

Then open http://localhost:8765. The data files under `site/data/` are generated and git-ignored.

Pages: the home page (the thesis that systems barely standardize supply cost, then the 2026 to 2028 margin squeeze with assumption sliders), hospital cards (`#/<provider number>`, with a squeeze verdict for general acute hospitals), `#/screen` (with starting lists at `#/screen/<list>`), `#/systems`, `#/transplant`, `#/makers`.

## Other tables

- `fct_hospital_squeeze`: latest full-year report per general acute hospital with the inputs for the margin squeeze (revenue, operating income, supplies, drugs, Medicaid revenue, likely 340B eligibility, system). Scenario defaults and their sources are in `dbt/seeds/squeeze_assumptions.csv`; the formulas are in `export/export_squeeze.py`.

- `hospital_card_metrics`: 14 card metrics per hospital and year, generated from `metrics/hospital_cards.ossie.yaml`.
- `fct_supply_spend`: supply spend per unit of activity, case mix and structure, per hospital and year.
- `int_case_mix`: estimated case mix index from Medicare discharges by DRG.
- `dim_hospital_exit`: whether each hospital is still in Medicare, and if not, when and how it left.

## Main table

`fct_hospital_year`: one row per hospital and cost report year, 2011 onward, with volumes, income statement, balance sheet, Medicare payment components, and direct costs for medical supplies, implants, drugs, pharmacy, central supply, laundry and linen, blood and organ acquisition, plus movable equipment balances, purchases, depreciation and lease cost, and the home office (parent system) each hospital reports.

Values are as hospitals filed them. Nothing here corrects or audits a filing.
