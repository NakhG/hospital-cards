# Hospital Supply Spending

What US hospitals spend on medical inputs and equipment (supplies and implants, drugs, linen, blood and organs, capital equipment) against comparable hospitals, built entirely from public federal data on a laptop.

**Live site: https://nakhg.github.io/hospital-cards/**

## What it finds

Each finding is tested by the probe named under it.

- **One year of Medicaid cuts and rising costs would take about $22B from hospital margins, and it falls hardest on nonprofit and public systems.** Run through each hospital's latest cost report and summed by health system (AHRQ Compendium), investor-owned chains' hospitals lose about 1.0 point of margin, nonprofit systems 1.7 and public systems 2.4. The nonprofit and public systems are also the largest buyers of supplies and drugs (CommonSpirit, Trinity, Ascension, the University of California each $3B to $4B a year).

- **160 hospitals spent the most on supplies for what they treat, two years running.** Supply cost per adjusted discharge is set against what hospitals with the same Medicare service mix (MS-DRG and APC), size, teaching, specialty programs, 340B status and state spend. A hospital is flagged only when it is in the costliest quarter on the cost report's supply lines and on all non-salary clinical cost, in both 2023 and 2024, so where it books supplies does not decide the flag. In 2024 they spent about $2.0B above the level marking the costliest quarter, an upper bound and not a saving; much of it sits at academic and public hospitals that Medicare data describe poorly (`probes/benchmark_probe.py`).
- **About $799M a year of hospitals' implant cost for Medicare patients sits above each health system's own best quarter (about 10% of that cost).** Each hospital's Medicare implant cost, inpatient (Worksheet D-3) and outpatient (Worksheet D Part V), is set against what its mix of MS-DRGs and outpatient APCs should cost at CMS's own device costs. Hospitals in the same system sit about 1.3x apart (25th to 75th percentile); a system accounts for 37% of the variation (13% by chance); 1.4x was the bar set in advance for the within-system claim, and an earlier inpatient-only figure of 1.5x was too wide (`probes/implant_outpatient_probe.py`).
- **Health systems pull their hospitals together, modestly.** On that booking-proof, mix-normalized measure, a hospital's system accounts for about a fifth of the variation in clinical non-salary cost beyond what nearby hospitals in other systems share (`probes/normalization_probe.py`).
- **A one-year stress test on total margin.** A Medicaid cut, supply and drug prices above revenue growth, possible tariffs and Medicare's 2027 outpatient rule push 148 of 2,062 hospitals now above zero below it (148 to 162 depending on how much supply spend the cost report captures), 43 of them outside health systems with under 90 days of cash. The Medicaid cut, scaled to each state's share of the law's federal cuts as KFF allocates them, does most of it.
- **Medicare's 2027 outpatient rule costs the 340B hospitals its drug cut applies to about $3.6B a year, net**, by CMS's own hospital-level estimates beyond the 2.3% update.
- **Lasting financial trouble after a hospital sale is rare:** 3 of 140 sales that could be followed (2.1%, plausible range 0.7% to 6.1%) against about 0.8% for comparable hospitals not sold, too few to call it an effect of the sale. Buyers do buy weaker hospitals (median margin on patient care before the sale -7.5% against -3.8%).
- **Class I device recalls rose from 71 events (6%) in 2013 to 125 (13%) in 2025** while recalls overall fell.
- **What adult transplant programs spend per usable kidney rose 51% from 2011 to 2024**, before inflation; per kidney transplanted it rose 71% because programs pass on a growing share of what they acquire.

Every figure is as hospitals filed it.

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
- **Benchmark:** a service-mix model (Medicare MS-DRG and APC mix, size, teaching, programs, 340B, state) for the supply flags, confirmed on a measure that does not depend on where supplies are booked (`export/export_benchmark.py`), and nearest-neighbour peers for the card comparisons. Every headline claim has a probe in `probes/`, and `.claude/agents/` holds the two reviewer briefs every finding passes before it is published.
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
python ingest/fetch_bundles.py   # TEAM files by hand; see the script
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
