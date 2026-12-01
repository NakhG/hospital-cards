# Hospital Supply Spending

What US hospitals spend on medical inputs and equipment (supplies and implants, drugs, linen, blood and organs, capital equipment) against comparable hospitals, built entirely from public federal data on a laptop.

**Live site: https://nakhg.github.io/hospital-cards/**

## What it finds

- **Health systems barely standardize what their hospitals spend.** Each hospital's supply and drug spending is compared with the 25 hospitals most like it in size, teaching, patient mix, case mix and specialty programs. Inside 84 health systems, the middle half of a system's hospitals sits 36 percentage points apart; random groups of the same hospitals sit 38 apart. AHRQ's independent system definitions give the same result. Bringing each hospital to the level of its own system's leanest quarter would be worth $12.9B a year.
- **Ownership changes how much hospitals spend, and barely how evenly.** Hospitals in investor-owned systems sit about 3% below their peers and those in secular nonprofit systems about 11% above, yet inside every ownership type sister hospitals spread almost as widely as random ones.
- **2026 to 2028 margin pressure, hospital by hospital.** Rising supply and drug prices, possible tariffs and Medicaid cuts are applied to each hospital's 2024 cost report with reader-set assumptions. Medicare's final 2027 outpatient rule is applied from CMS's own hospital-level estimates. At the sourced defaults, 138 of 1,343 hospitals above zero on patient care go below it; closing half their supply and drug gap covers 45.
- **Organ procurement costs rose 62% in five years.** Independent organ procurement organizations' cost per viable kidney went from $37,270 (2019) to $60,560 (2024), and programs served by costlier organizations pay more. Transplant centers passed on 26% of the organs they acquired in 2024, the practice a September 2026 HHS OIG audit tied to about $380M in Medicare payments.
- **Medicare's 2027 outpatient rule takes about $3.3B a year from 340B hospitals and gives $1.2B to the rest**, by CMS's own hospital-level estimates beyond the 2.3% update: 651 of 1,035 hospitals the drug cut applies to come out behind. An independent estimate from cost report Worksheets D Part V and E Part B agrees on direction (correlation 0.71).
- **Sold hospitals show financial warning signs about four times as often** as hospitals that stay with their owner (6.3% against 1.5%: revenue collapse, falling margin, unpaid bills piling up, negative cash), even among hospitals already losing money before the sale.
- **Half of hospital 340B contract pharmacy arrangements** are with pharmacies owned by an insurer or its PBM.
- **Contracting out housekeeping, dietary and maintenance roughly doubled from 2012 to 2024.** At 100 to 249 beds, hospitals that contract maintenance spend 36% less per adjusted patient day than those that run it in-house; under 100 beds, contracted housekeeping and maintenance cost more.
- **Hospitals furthest above their peers also hold the most stock** (69 days of supplies and drugs on hand against 47 for the leanest quarter, counted against peer-level spend). Counted in days of their own spend, the 1,904 benchmarked hospitals hold $2.7B of supplies and drugs beyond the median 53 days, much of it at system flagships. Equipment keeps ageing even as purchases hit a record $30.7B.

Every figure is as hospitals filed it. Gaps are where to look, not proof of waste.

## How it is built

```mermaid
flowchart LR
  S[70 federal files<br/>hashed in sources/manifest.json] --> I[ingest/<br/>7 fetch scripts]
  I --> W[(DuckDB)]
  W --> D[dbt: 40 models, 82 tests<br/>cell map as a seed]
  M[metrics/<br/>Ossie YAML] --> D
  D --> B[export/benchmark.py<br/>nearest-neighbour peers]
  B --> P[probes/<br/>one per claim]
  B --> E[export/<br/>JSON for the site]
  E --> X[site/<br/>static, parity-checked]
```

- **Data:** Medicare hospital cost reports (CMS form 2552-10, 2011 to 2024), organ procurement organization cost reports (CMS-216-94), Medicare inpatient and outpatient files, the CMS Provider of Services file, HRSA's 340B covered entity export, AHRQ's Compendium of U.S. Health Systems, FDA recalls and clearances, CMS ownership changes, and CMS's hospital-level impact file for the 2027 outpatient rule. Every file fetched is logged with its URL, size and hash in `sources/manifest.json`; `sources/registry.yml` records each source's review status and caveats.
- **Warehouse:** DuckDB, modelled in one dbt project (40 models, 82 tests including a reconciliation of raw worksheet cells against the figures CMS publishes). Which cost report cell feeds which field is data in `dbt/seeds/hcris_cells.csv`. Card metrics are defined once in Apache Ossie YAML and compiled into a dbt model.
- **Benchmark:** nearest-neighbour peers matched on structure and specialty programs, never on the spending compared; drug peers also share region, transplant and 340B status. Booking anomalies are excluded from totals, and every headline claim has a probe in `probes/` that tests it, including random-regrouping tests for the system finding and checks that the peer match leaves no structure behind.
- **Site:** static HTML and ES modules with ECharts, no build step. The scenario math runs in the browser and is checked against the Python export on every load.

The site's [How it's built](https://nakhg.github.io/hospital-cards/#/build) page walks through each stage and the rules that keep the numbers honest.

### With a health system's own data

The same architecture, designed for item-level data (not built): purchase orders, invoices, contracts, inventory by location and case-level supply use feed one governed metric layer; nightly peer-band monitoring raises alerts on drift, contract leakage, shortages and recalls matched to stock; an alert opens a read-only agent investigation that splits a variance into price, quantity and mix and tests explanations in a fixed order; and every number an agent writes is re-run by a deterministic query before a person sees it, the way the site re-runs its stress test against the export. Each layer extends a piece of this repository; the site page maps them.

## Layout

| Path | What it holds |
|---|---|
| `sources/` | Registry of every dataset and its review status; manifest of every file fetched |
| `ingest/` | Fetch scripts for each source |
| `dbt/` | Models, tests and seeds (cost report cell map, parent companies with sources, scenario assumptions) |
| `metrics/` | Card metric definitions in Apache Ossie format and the compiler |
| `export/` | The benchmark engine and the scripts that write the JSON the site reads |
| `probes/` | Analysis scripts behind each finding, written up in `SCOPING.md` |
| `site/` | The static site |
| `build.sh` | Metric check, dbt build and every export in one command |
| `scripts/publish_pages.sh` | Publishes `site/` with its data to the `gh-pages` branch |

`SCOPING.md` holds the findings with their numbers, `HANDOFF.md` the settled methodological rules, and `SITE_SUMMARY.md` a page-by-page description of the site.

## Setup

Requires Python 3.11 or later. Data, the DuckDB file and the Python environment live outside the repo in `HC_DATA_DIR`.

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
python ingest/fetch.py opps
python ingest/fetch_opo.py
python ingest/fetch_340b.py   # needs: python -m playwright install chromium
python ingest/fetch_opo_cost.py
python ingest/fetch_ahrq.py   # after downloading two files by hand; see the script
python metrics/compile.py
cd dbt && dbt build --profiles-dir .
```

After adding or changing columns in a seed, run `dbt build --profiles-dir . --full-refresh`.

## Site

```bash
HC_DATA_DIR="$HOME/hc-data" ./build.sh
"$HC_DATA_DIR/.venv/Scripts/python" -m http.server 8765 --directory site
```

Then open http://localhost:8765. The data files under `site/data/` are generated and kept out of the main branch; `scripts/publish_pages.sh` publishes them with the site.

Pages, one question each: the home page (one line per finding), `#/inputs` (each input category, inventory and cash), `#/hospitals` (the 2026 to 2028 margin test, including the 2027 340B rule) with `#/screen` and hospital cards (`#/<provider number>`), `#/systems`, `#/buyers`, `#/makers` (suppliers), `#/transplant` and `#/build` (how it is built), and a printable one-page brief per hospital at `#/brief/<provider number>`.

## Main tables

- `fct_hospital_year`: one row per hospital and cost report year, 2011 onward, with volumes, income statement, balance sheet, Medicare payment components, direct costs for supplies, implants, drugs, linen, blood and organ acquisition, movable equipment, and the home office each hospital reports.
- `fct_supply_spend`: spend per unit of activity, case mix and structure, per hospital and year.
- `fct_hospital_squeeze`: latest full-year report per general acute hospital with the inputs for the margin test, 340B participation and contract pharmacies.
- `int_program_mix`: specialty programs and service-line shares used in peer matching.
- `fct_transplant_program_year`, `fct_opo_cost_year`: transplant programs and organ procurement organization costs.

Values are as hospitals filed them. Nothing here corrects or audits a filing.

Built by [George Nakhleh](https://nakhg.github.io).
