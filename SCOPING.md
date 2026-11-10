# Healthcare side projects: plan

Updated 2026-11-09 (second pass). Replaces the first-pass scoping.

## Where things stand

Built and passing (`dbt build`, 20 of 20):

- 14 years of Medicare hospital cost reports, 2011 to 2024, loaded on a laptop with DuckDB and dbt.
- `fct_hospital_year`: 84,893 hospital-years across 7,130 hospitals, with volumes, income statement, balance sheet, Medicare payment components and supply-chain cost lines.
- A reconciliation test: values read from raw worksheets equal the values CMS publishes, wherever the two files hold the same report.
- Every file fetched is logged with its URL, size and hash in `sources/manifest.json`.

Not built: metrics, similarity search, exit labels, the site, any modeled layer.

## What the data says about the supply areas

Earlier I wrote that linens and blood had no public data. That was wrong. The cost report has a line for each.

| Area | Cost report line | Hospital-years with data (of 84,893) | Verdict |
|---|---|---|---|
| Laundry and linen | Worksheet A line 8 | 76,957 | Strong. Usable as a card axis today. |
| Medical supplies | line 71 | 70,600 | Strong |
| Drugs charged to patients | line 73 | 74,311 | Strong |
| Pharmacy | line 15 | 50,078 | Partial. Overlaps with line 73 by hospital convention. |
| Implantable devices | line 72 | 53,346 | Partial. About 3,800 hospitals a year. |
| Blood (lines 62 and 63 combined) | Whole blood and red cells; blood storing and processing | 30,084 | Partial but workable. About 2,040 hospitals a year. Hospitals use one line or the other; only 406 hospital-years use both. |
| Organ acquisition | lines 105 to 112 | 3,344 | Complete for its population: about 240 transplant hospitals a year. |
| DME rented, DME sold | lines 96, 97 | 57 and 43 reports in 2022 | Not usable. See below. |

Coverage is stable across all 14 years. Line names were checked against the labels hospitals file with each line.

Three cautions from this round:

- **Sublines.** Hospitals split a line into sublines (73.01, 73.02). Reading only the main line understated drug cost by $27.5B over 14 years, about 3.5%. The seed now sums sublines. Checked for FY2022: summing every line and subline below the Worksheet A subtotal reproduces the subtotal exactly on 5,966 of 5,985 reports. This check is not yet a dbt test.
- **Accounting convention.** Hospitals book the same cost on different lines. Pharmacy versus drugs charged is the clear case. Similarity search must use combined axes (central supply + medical supplies + implants; pharmacy + drugs), or it will cluster hospitals by how they keep their books.
- **Direct cost only.** These are Worksheet A column 7 values: cost before overhead allocation.
- **Cash is not comparable across ownership types.** Cash and temporary investments come to less than one day of operating expense in 35% of hospital-years, and in 68% for control type 4 (investor-owned corporations, by my reading of the code). Hahnemann reports cash of $1,400. Hospitals owned by a system often hold cash at the parent. Days cash cannot be a card axis as filed, and other balance sheet ratios need the same check.

## The exit signal works

"What happened next" depends on knowing when a hospital stopped. A hospital's last filed year does that.

- Between 41 and 122 hospitals stop filing each year. The most recent years are inflated by late filers.
- Hahnemann University Hospital's last report ends 2019-09-06, a 249-day final period. That matches its closure.
- Its trajectory is in the data: operating margin went from -2% in 2011 to -26% in 2018 and -54% in the final period. Supplies and implants fell from 8.8% of operating expense to 4.9% at the end.
- Crozer-Chester still files through 2024. The data lags closures by a year or more.

Open: "stopped filing" mixes closures with mergers into another provider number and conversions to a different facility type. Separating them needs the ownership-change and provider files, both located but not yet opened.

## The pasted master spec: what holds up

| Claim in the spec | Finding |
|---|---|
| Linen spend per bed as a metric | Holds. Data exists for 91% of hospital-years. |
| Rented DME versus capital spending as a distress signal | Does not hold. Lines 96 and 97 (labeled "Durable Medical Equip-Rented" and "-Sold") carry a cost on about 50 reports a year. By my reading of the form they record equipment the hospital rents or sells to patients, not its own leasing; I have not confirmed that against the instructions. Capital data is on Worksheet A-7, present on about 5,900 reports. |
| Hahnemann as a failure trajectory | Holds, and is stronger than the spec describes. |
| "Your profile looked like Mayo in 2012 before their logistics restructuring" | The match is computable. The narrative about why is invented. Headlines can state the resemblance, never the cause. |
| Worksheet D-4 organ acquisition costs | Holds. Per-organ worksheets exist for 116 to 221 hospitals in 2022. Layout must come from the form instructions. |
| 9.5% implant record error rate, attributed to AJMC | Not found. A search turned up related figures (an industry work group estimate of an error every 3 to 5 keyed devices; 18% of 2020 recalls carrying a device identifier) but not this one. Needs a real citation or a different parameter. |
| 8% to 13% blood wastage | Too loose. Literature found: platelets roughly 8% to 20% in hospitals; red cells under 1% in a 12-million-unit US study. The component must be named. |
| Trauma level designations | No federal dataset found. Would come from state lists or the American College of Surgeons. |
| DuckDB in the browser over range requests on GitHub Pages | Holds so far. Your Pages site returns partial content for a range request on an HTML file. Not yet tested with a Parquet file and the query engine. |
| Ossie YAML as the metrics layer | Plausible, unproven. See architecture. |

## Architecture

```
sources/registry.yml      what exists and how far each source is verified
ingest/                   fetch, hash, convert to Parquet
dbt/
  seeds/hcris_cells.csv        which worksheet cell feeds which field
  seeds/assumptions.csv        (planned) every modeled parameter
  models/staging               one model per source file
  models/intermediate          field extraction, entity matching
  models/marts/observed        facts from filings
  models/marts/modeled         (planned) anything computed from assumptions
metrics/                  (planned) metric definitions, one file per metric
site/                     (planned) static site, published to GitHub Pages
```

**Observed and modeled stay apart.** This is the rule that makes synthetic data safe to include.

- Every modeled parameter is a row in `assumptions.csv`: value, low, high, citation, and a status of cited, estimated or placeholder.
- Modeled marts live in their own folder and carry a `modeled` tag. No modeled column is ever written into an observed table.
- The site's toggles and sliders are generated from `assumptions.csv`. The reader moves the same parameters the model used, within the cited range.
- Modeled figures are shown for hospital types or anonymous examples. A simulated number is never attached to a named hospital as if it were observed.

**dbt practices in use:** staging, intermediate, marts layering; raw files kept outside the repo and pinned by hash; tests on keys plus a reconciliation test against a second publication; field-to-cell mapping held as seed data so the methodology drawer and the SQL read the same definition.

**dbt practices not yet in place:** declared sources with freshness checks (staging reads files directly); a model contract on the mart; unit tests for the subline logic and the report-selection rule; column-level documentation.

**Ossie (metrics layer).** Apache Ossie is in the incubator. The repo has a spec, a JSON schema, a validator, a Python SDK and a dbt converter in a sibling repo. I have not read the spec or confirmed DuckDB expressions work. Plan: write one ratio metric (operating margin) in Ossie, validate it, and generate the site's methodology drawer from it. If that takes more than a session, fall back to a plain YAML file with the same fields and convert later.

**Tuva.** Tuva is a claims data model. It does not cover cost reports, so it adds nothing to the hospital cards. It fits two places: its terminology and reference seeds (drug codes, provider reference data) for the supplier work, and its synthetic claims for the drug claim lab.

**Front end.** JavaScript or TypeScript. Rust and Go do not apply to browser animation; the only compiled piece is DuckDB's own WebAssembly build.

| Job | Choice | Status |
|---|---|---|
| Charts and morphing transitions | ECharts 6, with universal transitions | You know it; current release |
| Scroll-driven sequences | GSAP | Free for commercial use since April 2025, per its license FAQ |
| Smooth scrolling | Lenis | Not verified |
| Queries in the browser | DuckDB-WASM, loaded after first paint | Range requests confirmed on your Pages site |
| First paint | Small precomputed JSON per hospital | So the page is useful before the query engine loads |
| Build | Vite, static output | No server |

The full mart exports to a 15 MB Parquet file, so the browser can hold all of it. The similarity search can run client-side.

## Modules

One slice ships first. The other areas each get a time-boxed probe with a written go or no-go recorded in the registry, so each one is tried and each result is kept.

### Ship first: hospital cards with historical twins and endings

Projects 1 and 2 of the pasted spec are one product: find a hospital's twins across all years, then show how each twin's story ended.

- Card axes: operating margin, payer mix, occupancy, uncompensated care, labor, and a supply face (supplies and implants, drugs and pharmacy, linen per patient day). A liquidity axis is wanted but blocked by the cash finding above.
- Twins: nearest neighbors across all hospital-years on standardized axes.
- Endings: still filing, stopped filing, changed owner.
- Backtest before launch: did the 2016 twins of hospitals that later stopped filing look different from the rest?
- Launch piece: Hahnemann's nine years, then the hospitals that resemble it now.

### Probes

| Probe | Question to answer | First step | Go if |
|---|---|---|---|
| Organs | Can acquisition cost per transplant be compared across centers and tied to the procurement organizations' federal tiers? | Pull the D-4 layout from the form instructions; open the procurement organization cost report, which CMS publishes as its own form | Per-organ cost and counts load cleanly for most of the 240 centers |
| Linens | Does linen cost per patient day carry signal, or mostly outsourcing noise? | Distribution by hospital type and year; check against housekeeping | Stable within hospital, varied across peers |
| Blood | Is blood cost per case usable for the 1,300 hospitals reporting it, and can a modeled wastage layer sit on top? | Coverage by hospital type; build the assumptions rows from the wastage literature | Coverage is not concentrated in one hospital type |
| Supplier matching | Can a manufacturer be followed across FDA recalls, the device identifier database and Open Payments? | Confirm what entity each file names. Medicare's DME "suppliers" may be dealers, not makers, which would make that join by product category | A top-50 manufacturer list matches across at least two sources |
| Capital equipment | Do reinvestment rate and equipment age separate hospitals that later exit from those that do not? | Add Worksheet A-7 movable equipment (balances, purchases, disposals, depreciation, lease cost) and Worksheet G accumulated depreciation to the seed; compute across all years | The two metrics are stable within a hospital and differ for hospitals in their last five filed years |
| Plasma | Is there any structured source? | FDA's blood establishment registry lists collection centers; only a query tool was found, no bulk file | A center list can be extracted |

### Later

Medicare payment waterfall, payer cards, drug claim lab. Unchanged from the first pass.

### Probe results: linens, blood, organs (2026-11-09)

Every figure below is reproduced by `python probes/supply_probes.py`.

**Linens: go, as a descriptive axis. No distress signal.**

- The right denominator is adjusted patient days (inpatient days scaled up by outpatient activity). Per inpatient day, critical access hospitals look twice as expensive as general acute hospitals ($40 against $21.50). Per adjusted day the size effect disappears: general acute medians sit between $8.12 and $9.10 across all five bed-size bands.
- Spread is wide and persistent. General acute, 2022: 10th percentile $3.15, median $8.52, 90th percentile $16.30. Year-to-year correlation is 0.86, and 78% of the variation is between hospitals.
- In-house against contract laundry barely matters to the level: $9.03 against $8.26. The outsourcing concern does not break the metric.
- The share of general acute hospitals with laundry salaries on the line fell from 53% in 2011 to 35% in 2022. The 2024 figure reads 20%, a drop steep enough that it needs checking before anyone quotes it.
- Within bed-size bands, hospitals in their final five filed years show no consistent difference from hospitals still filing. The gap seen earlier on the per-inpatient-day measure was a size effect.

**Blood: partial go. Reporters only, and not as a similarity axis.**

- 51% of general acute hospitals report a blood line, rising from 27% under 50 beds to 73% at 400 beds and over.
- A blank is unknown, not zero. 87% of non-reporters carry operating room cost, so they use blood and book it elsewhere.
- The two lines can be combined. Median cost per discharge is $129 for hospitals using line 62 only and $138 for line 63 only.
- Stable for reporters: year-to-year correlation 0.84.
- Reported blood cost was $4.25B in 2011, dipped to $3.85B in 2017 and reached $5.14B in 2024.
- A wastage layer stays in the modeled tier. The lines do not separate platelets from red cells, whose wastage rates differ by an order of magnitude, so it needs a product-mix assumption as well.

**Organs: go on cost and counts. The link to procurement organization tiers is still open.**

- Layout taken from the form instructions (Provider Reimbursement Manual 15-2, section 4028), not from memory. Worksheet codes were matched to organs by which Worksheet A cost line they accompany: K kidney, H heart, L liver, P lung, N pancreas, I intestine, S islet.
- The count identities hold. Organs acquired equal organs disposed of on 212 of 221 kidney programs in 2022.
- 2022 programs and median acquisition cost per usable organ: kidney 221 programs, $77,136; liver 131, $102,299; heart 134, $147,803; lung 70, $137,710; pancreas 116, $73,247.
- Kidney spread across programs: 10th percentile $47,113, 90th percentile $115,742. Year-to-year correlation 0.83.
- The metric is per usable organ, which includes organs passed on to other hospitals (38,340 usable kidneys against 27,044 transplanted in 2022). Cost per usable organ rises with the share transplanted in-house (correlation 0.59) and the share purchased from procurement organizations (0.52). Volume explains nothing (-0.02). Any peer comparison has to adjust for that mix.
- Kidney trend, 2011 to 2024: median cost per usable organ $62,218 to $93,945; median cost per transplant $79,613 to $135,449. A 2023 change to the form's definitions does not drive this. On a constant denominator the series runs $62,610 to $93,158.
- 51% of kidneys acquired in 2022 were purchased from procurement organizations.
- Not done: the procurement organizations' own cost reports, and matching transplant programs to the organization and federal tier that serves them.

### Probe result: supplier matching (2026-11-10)

Reproduced by `python probes/supplier_match_probe.py --api`.

**Verdict: go for manufacturer recall cards with a curated parent list. Medicare revenue per manufacturer is a no-go.**

What each source names:

- FDA recalls and enforcement reports: the recalling firm, as free text, plus a firm number that identifies a site.
- FDA device identifier records: the labeling company and its product codes.
- Open Payments: the reporting manufacturer, with alternate names, under CMS's own ID.
- Medicare DME files: the billing dealer, pharmacy or practice. Not the maker. With no public crosswalk from billing codes to FDA product codes, Medicare revenue cannot be attributed to a manufacturer. The original supplier card promised this and it has to come out.

Findings:

- A recall record is one recalled product. 59,705 records make up 22,706 recall events, so counts must be by event or kit packers dominate.
- Recall class lives on the enforcement file. 68% of recall records link to it by product recall number: 3,680 class I, 35,758 class II, 1,040 class III.
- Names are badly fragmented inside FDA's own data: 4,347 spellings, 3,600 after cleaning. Philips appears under 46 spellings and Medtronic under 81 once subsidiaries are rolled up. The firm number does not solve it: 294 cleaned names span several numbers.
- With a curated list of 35 parent patterns, the top 50 companies hold 55% of all recall events. Largest by events: Siemens Healthineers 1,048, Philips 894, Medtronic 846, Stryker 711, Zimmer Biomet 697. Medtronic has the most class I events, 87.
- Open Payments: 47 of the top 50 recall companies are found by an exact cleaned spelling, covering 93% of their events, and 48 with the parent list. I read all 48 pairs and they are the right companies.
- A hard key within FDA only goes so far. 65% of recall records carry a premarket number, and in a sample of 60 recalled products since 2018, 35 had that number in the device identifier records.
- Searching device identifier records by a company's most common recall spelling finds 41 of 50. The misses include Stryker and BD, which plainly have records under other spellings.

Limits:

- The parent list is 35 patterns written from memory of who owns whom. Each row needs checking before publication.
- Finding a company in Open Payments is not the same as finding all of its reporting entities. Payment totals per company need the parent list applied on that side and checked.
- Ownership changes over time are not modeled. A recall is attributed to today's parent.

### Capital equipment: what was checked (FY2022)

- Worksheet A-7 Part I, movable equipment: ending balance on 5,658 reports, purchases on 5,000. Beginning balance plus acquisitions minus disposals equals ending balance on all 5,658, so the layout is read correctly.
- Depreciation on movable equipment (Part III): 5,270 reports. Lease cost on movable equipment: 2,484 reports. This is capital-related lease cost. Short-term operating rentals are not reported separately anywhere, so "rental bleed versus owning" cannot be observed.
- Accumulated depreciation is on Worksheet G (line 24, 4,940 reports), not on A-7. Equipment age is accumulated depreciation divided by annual depreciation, drawing on both worksheets.
- Worksheet A line 66 is Physical Therapy, not rentals.
- The FDA device database lists models and makers. Nothing public says which hospital owns which machine, so recall exposure per hospital can only be modeled.

**Result after loading all years (in `fct_hospital_year`, build passing):**

- Coverage: reinvestment rate computable for 69,413 hospital-years, equipment age for 61,193, lease cost present on 33,149.
- Equipment balances are comparable across ownership types. Only 3% to 5% of general acute hospital-years in the main ownership types report no balance, against 30% to 68% for cash.
- General acute medians, 2011 to 2024: reinvestment rate fell from 7.6% to 6.7% of the opening balance; equipment age rose from 8.8 to 10.2 years.
- Exit signal: in their final five filed years, general acute hospitals that stopped filing by 2021 had a median reinvestment rate of 5.4%, against 6.9% for hospitals still filing in 2024. Equipment age showed no difference (8.7 against 9.2 years). These are unadjusted medians and exits include mergers.
- Hahnemann: purchases ran 2% to 6% of the opening balance through 2016, then 0.4% and 0.5% in its last two years. Age cannot be computed for those years because no depreciation was reported after its 2018 sale.
- Two tests added: the equipment balance must roll forward, and the balance sheet figure must equal the one CMS publishes. The second caught that balance sheet lines have to be summed across all four fund columns.

**Verdict: go for reinvestment rate as a card axis. Equipment age is a useful descriptive axis and a weak distress signal on this first look.**

## Accounting traps: checked against the data

A pasted "trap matrix" listed six structural quirks. Verdicts, from FY2022 unless noted:

| Trap as stated | Finding | Handling |
|---|---|---|
| Systems pool cash and equipment at the parent | Half right. Among general acute hospitals, cash is under one day of expenses for 46.6% of those reporting a home office and 8.4% of those without. Equipment shows no such gap (4.5% against 3.7% with no balance). Cash is pooled; equipment is not. | Liquidity is only comparable among hospitals without a home office. Equipment metrics need no adjustment. |
| Group by a system ID from Worksheet S-2 | Holds. Line 140 carries a home office yes/no on every report (4,749 yes of 5,985) and a home office number on 3,710, with 638 distinct numbers. Names are free text and messy; numbers are cleaner but contain typos. | Loaded for all years. See below. |
| Impute parent assets to child hospitals by bed count | Not supportable from this data. The parent's balance sheet is not in the hospital cost report, so there is nothing observed to allocate. | If wanted, it belongs in the modeled layer with a stated assumption. |
| Provider numbers merge and change mid-series | Real. Already visible as hospitals that stop filing. | Ownership-change and provider files, located but not yet opened. |
| Fiscal years differ in end month and length | Real. | `period_days` and `is_partial_year` are already in the mart. Flows will be annualized when metrics are defined; balances will not. |
| Reclassifications move costs between lines; sum columns 1, 2 and 4 | The effect is real and large: reclassifications supply $26.4B of the $36.7B in medical supplies and $46.4B of the $74.5B in drugs. The fix is not the one stated. Column 7, which the models already read, equals columns 1 + 2 + 4 + 6 on every report checked. Columns 1, 2 and 4 alone would omit adjustments. | No change needed. Worth a dbt test. |
| Critical access and other hospital types distort peer groups | Real. | `facility_type` is in the mart; twins and medians will be computed within type. "Academic medical center" is not a CMS type and would be derived from resident counts. |
| Implant records fail to join to FDA identifiers 90% of the time | Not testable here. No hospital record data is in this project, and the figure has no source. | Modeled layer only. |

The pasted SQL again treats Worksheet A line 66 as rented equipment. Line 66 is Physical Therapy.

### Health system dimension (loaded, all years)

`fct_hospital_year` now carries `has_home_office`, `home_office_number`, `home_office_name` and `home_office_state`, from Worksheet S-2 lines 140 to 143.

- The yes/no flag is answered on 98% to 99% of hospital-years in every year. About 4,300 to 4,700 hospitals a year report a home office.
- A home office number is present on 2,900 to 3,700 hospital-years a year, about 600 distinct numbers. Of the 63,818 hospital-years with a home office, 16,910 give no number.
- Cleaning (case, punctuation, letter O read as zero) merged 1,121 filed spellings into 1,085. Names are much worse: 595 of 1,083 numbers appear under more than one name.
- The cash finding holds across all years for general acute hospitals: cash under one day of expenses in 43.4% of hospital-years with a home office, 7.1% without.
- The number changes when ownership changes. Crozer-Chester moves from its own system's number in 2011 to Alta Hospitals System by 2016. Hahnemann files under Tenet through 2016 and gives no number after its 2018 sale.

Limits: numbers come in several formats, so one system may file under more than one number, and a quarter of system hospitals give none. This is a filed identifier, not a curated system roster. It is good enough to flag system membership and detect ownership changes; system-level rollups need a check against a second source.

## Who this is for, stated carefully

The pasted spec promises account prioritization for vendors and target screening for private equity. The data supports a narrower claim: a public, sourced view of where a hospital sits among peers and how similar hospitals fared. Cost reports are annual, lag by a year or more, and are as filed. That is enough for screening and conversation, and it should be described that way.

## Next steps

The linen, blood and organ columns are already in the mart, so the probes are cheap to start. Which comes first is your call.

**Cards first:**
1. Open the ownership-change and provider files; label exits as closure, merger or conversion.
2. Define the card metrics; write the first one in Ossie.
3. Twins search and the backtest.
4. Site skeleton with the Hahnemann piece.
5. Probes, one at a time.

**Probes first:**
1. Linens, blood and organs: distributions, peer variation, go or no-go for each.
2. Supplier matching: confirm entity types, try the top-50 match.
3. Then the cards, with whichever supply axes earned a place.

Either way, first: turn the Worksheet A subtotal check into a dbt test.
