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

### Recall linkage: what a pasted "best practices" note got right (2026-11-10)

Reproduced by `python probes/recall_linkage_probe.py --api`.

- **Category needs no linkage at all.** 99% of recall records carry an FDA product code, and 98% already have device class and medical specialty attached. A manufacturer card can break recalls down by device type straight from the recall file.
- **The device identifier is printed in recent recalls.** A 14-digit identifier appears in the text of 0% of recalls begun before 2014, 7% for 2014 to 2018, 42% for 2019 to 2022 and 80% for 2023 onward. This is the note's best idea, and it should be the first route tried, ahead of the premarket number.
- **Sample of 80 recalled products since 2019.** Identifier in text: present on 50, found in device records for 46, same company on 37. Premarket number: present on 43, found for 21, same company on 14. Model or catalog pattern, tried only where both failed: present on 16, found for 8, same company on 4. Linked by any route: 62. Linked with the company agreeing: 49.
- **Model number matching is a coin flip without a company constraint.** Half its matches belonged to a different company.
- **The confidence scores in the note (1.0, 0.9, 0.75, 0.5) are invented.** The measured ordering is identifier, then premarket number, then model. Tiers should carry measured precision from a hand-checked sample, or just a label.
- **Name cleaning.** The note's rule strips "medical" and "healthcare". It reduced 4,347 spellings by 16%, against the 40% to 50% it claims, and about the same as the rule already in use. Some of its extra merges are right (Bayer with Bayer Healthcare) and some are not (it reduces a firm called "Medical" to an empty string). The curated parent list does the real work.
- **Top manufacturers hold 55% of recall events here, not the 80% the note states.**
- **Probabilistic matching (Splink) is a reasonable later tool for the long tail.** It is not needed for cards covering the top companies.

The same-company check is crude. Private-label and distributor recalls legitimately name a different firm than the device record, so it understates agreement.

Product-level linkage matters only for a layer that asks which specific items are affected. The manufacturer cards do not need it.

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

## Cards: what is built (2026-11-10)

- **Exit labels** (`dim_hospital_exit`). From the CMS provider file, which covers 7,124 of the 7,130 hospitals. Its termination date matches the last Hahnemann report to the day and already shows the 2025 exit of Crozer-Chester. Counts: 853 "closure or merger", 250 status change, 82 merger, 54 involuntary, 36 voluntary withdrawal.
- **The main limit on labels.** CMS code 01 means "merger, closure" and does not say which. The ownership-change file resolves 82 of 650 such exits since 2016 as mergers. The rest stay unresolved, and nothing before 2016 can be resolved.
- **Metrics in Ossie** (`metrics/hospital_cards.ossie.yaml`). 14 metrics, each a ratio of sums, validated against the Ossie JSON schema pinned at a known commit. `metrics/compile.py` generates the dbt model from the file and can check the model is current. The spec version used is 0.3.0.dev0, which Ossie calls unreleased.
- **Build:** 39 steps pass, with the one expected warning on cost lines that do not add up.

## Twins backtest: result

Reproduced by `python probes/twins_backtest.py`. The design is written at the top of that file and was fixed before any result was seen. Query years 2018 and 2020 were held out and scored once; they are now spent.

**What was tested.** For a general acute hospital report in year Y, find its 50 nearest look-alikes among reports from year Y-4 or earlier, and score it by the share of those that left Medicare within three years. Compare with margin alone and with a plain logistic regression on the same eleven axes.

**Outcome.** Leaving Medicare within three years, mostly under the "merger, closure" code. It still contains unresolved mergers. The final report of each exiting hospital is excluded, so this is about hospitals that filed at least once more.

| Method | AUC 2018 (held out) | AUC 2020 (held out) |
|---|---|---|
| Twins | 0.814 | 0.738 |
| Logistic regression | 0.804 | 0.759 |
| Margin alone | 0.765 | 0.669 |

Pooled over the two held-out years: 79 exits among 5,552 hospitals.

- Twins are **comparable to a plain logistic regression**: difference -0.015, interval -0.060 to +0.029.
- Twins are **probably better than margin alone**: +0.052, interval -0.004 to +0.106. When every exit type is counted the gain is clear (+0.058, interval +0.022 to +0.098), and there the logistic is slightly ahead of twins.
- **Flagging is weak in absolute terms.** Flagging the top tenth catches 13 to 19 of roughly 40 exits a year, and 5% to 7% of flagged hospitals actually leave. More than nine in ten flagged hospitals stay open. No named hospital can be described as likely to close on this basis.
- **What drives it:** low occupancy and small size, then outpatient share and margin. Supply share, drug share, uncompensated care and payer mix carry almost no weight.
- **Missing data is itself a signal.** Reports missing any axis have a 5.6% exit rate against 1.7% for complete ones, and they are excluded.
- The case for twins is that they can be shown and explained, not that they are more accurate.

## Why the method missed Hahnemann

Reproduced by `python probes/hahnemann_diagnosis.py`. This looks at one hospital after the fact, so it explains the miss and is not evidence about accuracy.

**Its 2016 report, three years before closure:**

| Axis | Value | Percentile | Effect on logistic score |
|---|---|---|---|
| Margin on patient services | -19.1% | 9th | raises risk (+0.58) |
| Outpatient revenue share | 30.3% | 5th | raises risk (+0.83) |
| Occupancy | 69.3% | 76th | lowers risk (-0.65) |
| Beds | 379 | 86th | lowers risk (-0.84) |

- Hospitals that leave Medicare are typically small and half empty. Hahnemann was large and full, so its look-alikes were big urban hospitals such as Jersey City Medical Center. None of its 50 twins left within three years. Twin score 0.00, rank 1,318 of 2,879.
- **Margin alone did flag it:** rank 270, inside the flagged tenth of 287. Adding more axes un-flagged it.
- The 2020 report of Crozer-Chester scores the same way: 0.00.

**Simple baselines, query years 2016, 2018 and 2020 pooled (145 exits among 8,431 hospitals, top tenth flagged):**

| Method | AUC | Precision | Recall | Missed |
|---|---|---|---|---|
| Twins | 0.770 | 6.9% | 40.2% | 59.8% |
| Logistic regression | 0.767 | 6.3% | 36.6% | 63.4% |
| Margin alone | 0.723 | 5.5% | 31.7% | 68.3% |
| Altman-style Z score | 0.664 | 5.5% | 31.9% | 68.1% |
| Equity ratio alone | 0.654 | 6.2% | 36.1% | 63.9% |
| Days cash on hand alone | 0.625 | 3.4% | 20.0% | 80.0% |

Debt service coverage cannot be computed: cost reports carry no principal repayments. The Z score uses net income in place of earnings before interest and tax.

**Standalone or parent?** Standalone, by provider number. Cost reports hold no parent balance sheet, so parent liabilities cannot be added. The balance sheet Hahnemann itself filed shows why that matters:

| Year | Home office | Equity ratio | Current ratio | Days payable |
|---|---|---|---|---|
| 2015 | Tenet | 0.55 | 3.35 | 12 |
| 2016 | Tenet | 0.53 | 2.90 | 11 |
| 2017 | Tenet | 0.47 | 3.34 | 9 |
| 2018 | none reported | -0.19 | 0.84 | 63 |
| 2019 | none reported | -1.53 | 0.39 | 96 |

Days payable is payables divided by daily cash expense, using each report's own length (the 2019 report covers 249 days).

- Under Tenet the balance sheet looked healthy. Payables ran below the median from 2014 and were in the bottom fifth by 2017. Days cash read zero through 2017, when cash sat at the parent, and 7 and 2 days in 2018 and 2019.
- The collapse appears only in the 2018 report, after the sale. Medicare's contractor received that report on 2019-06-03, three months before the hospital's termination date.
- **Balance sheet measures work where the hospital has no parent, and not otherwise.** Among hospitals reporting no home office (28 exits among 1,577 hospitals across the three query years), an Altman-style Z score reaches AUC 0.840, equity ratio 0.820 and days cash 0.763, against 0.682 for margin alone on the same group. Across all hospitals the same measures score 0.63 to 0.66, as in the table above. The no-parent group is small, so treat its figures as a strong hint.
- **Adding balance sheet measures to the model for all hospitals does not help.** Tested on 2019 and 2021, years the backtest had not used and which are now used too: AUC 0.825 without and 0.818 with in 2019; 0.777 and 0.786 in 2021. With them, the 2016 Hahnemann report ranks 1,947 of 2,849.
- Lead time: 11 of the 216 exits counted across the three query years came within 150 days of the fiscal year end, before that report would normally have been filed.

**On the pasted critique.** It is right that parent-level accounting hides distress, and right that balance sheet measures carry signal: they do, for hospitals with no parent. Three of its claims do not survive the data:

- It says the method leaned on Worksheet A supply costs. Supply share was one axis of eleven and carried almost no weight.
- It says the method did no better than an Altman Z score. Twins and logistic score 0.77 against 0.66.
- It says 2016 to 2018 data would show payables past 110 days and cash under 15. Payables were 9 to 12 days through 2017, 63 in 2018 and 96 in the final 2019 report. They never passed 110. Cash was near zero in every year, mostly because the parent held it.

Its proposed fix (a Merton model, gradient boosting, risk tiers) is untested here. A Merton model needs market equity values, which nonprofit and private hospitals do not have, and 30 to 60 exits a year is thin for a flexible model.

## Two follow-up notes on distress modeling: what held (2026-11-10)

Reproduced by `python probes/exit_label_probe.py`. Exploratory.

**Claim: the exit label is mostly healthy hospitals being acquired, and that noise caused the miss.** Not supported. The last full-year report before the final one, for exits since 2016:

| Group | Hospitals | Median margin | Positive margin | Median occupancy | Median beds |
|---|---|---|---|---|---|
| Unresolved "merger, closure" | 261 | -13.9% | 17% | 28% | 55 |
| Known mergers | 69 | -8.2% | 35% | 45% | 100 |
| Status change | 139 | -24.4% | 12% | 21% | 33 |
| Still active, 2016 to 2022 | 20,325 reports | -1.1% | 46% | 56% | 148 |

- The unresolved exits look far worse than active hospitals and worse than known mergers. The label is mostly real distress, so cleaning it would not have made Hahnemann stand out. Hahnemann was missed because it was large and full.
- The note also has the CMS codes wrong. Code 01 is "merger, closure"; 02 and 03 are other voluntary reasons.
- Among hospitals with no home office, the unresolved exits had a median equity ratio of 0.03 against 0.54 for active hospitals. This agrees with the earlier balance sheet finding.

**Claim: label exits as distress when days cash is under 15.** Not usable. 61% of active hospitals with a home office report days cash under 15, because the parent holds the cash. Even among active hospitals with no home office it is 24%. Defining the label from the balance sheet and then predicting it from the balance sheet would also be circular.

**Claim: layoff notices can separate closures from mergers.** Plausible and untested. No official national file exists. An open-source scraper and several aggregators claim 46 to 47 states; none was checked. It would be an independent label source, at the cost of another round of name matching.

**Claim: provider billing continuity can separate them.** Plausible, heavy, and not attempted.

**Claim: track trajectory, and compare a hospital with its sister hospitals.** Half right. Scored on query year 2022, which nothing else had used (43 exits among 2,592 hospitals; its window runs to the edge of the termination data):

- Adding three-year changes in discharges, occupancy and margin lifts AUC from 0.753 to 0.781. Difference +0.028, interval +0.001 to +0.054.
- Almost all of that is discharges. The three-year change in discharges alone scores 0.759, as well as the full eleven-axis model.
- Comparing with sister hospitals does not help: 0.754 against 0.781 for the hospital's own change, among system hospitals with at least three sisters (21 exits).

**Claim: score system-owned hospitals at the consolidated parent level.** Not possible from cost reports. Summing the children's balance sheets does not recover what the parent holds. It would need company filings for public chains and bond disclosures for nonprofits, which is a separate project.

**Claim: a standalone track reaches AUC 0.840.** That figure rests on 28 exits. It is a strong hint and should not be quoted as a benchmark.

Net: one real addition (falling discharges), one promising untested source (layoff notices), and nothing that changes the main result.

## Direction (decided by George, 2026-11-10)

The cards show how a hospital runs and who runs like it, across supply, drug, linen, labor and capital measures. How similar hospitals fared stays on the card as context, described as a base rate and never as a forecast. Hahnemann is no longer the launch piece.

Why: the outcome of interest (financial distress) and the information of interest (supplies, drugs, operations, blood, organs, linens, capital equipment) do not connect well, and the information matters more. Exits are driven by occupancy, size and falling volume, and for standalone hospitals by the balance sheet. The two supply measures tested carried almost no weight.

What carries over from the distress work: the exit labels, the base rates, and falling discharges as a context line on a card.

## Site skeleton (2026-11-10)

A static site under `site/`, with no build step: plain HTML, CSS and one JavaScript module, and ECharts 6.0.0 from a CDN. Node is not installed on this laptop and nothing here needs it. `export/site_data.py` writes the JSON it reads, and `./build.sh` runs the metric check, the dbt build and the export in one command.

**What a card shows**

- Fourteen measures in five groups, each with its value, its percentile among hospitals of the same type that year, and its own history. Any year from 2011 on can be selected.
- A radar shape of eight percentiles, for likeness at a glance.
- A methodology drawer for every measure, generated from the Ossie file: description, formula, inputs with worksheet references, plausible range, caveat, history chart.
- "Hospitals that run like it": six from today and six from earlier years, with where each earlier hospital is now. Any of them can be laid over the card for comparison.
- "How similar hospitals fared": one sentence, general acute hospitals only.

**Two look-alike lists, kept apart**

- The "runs like it" list uses seven operations and supply measures plus bed count: supplies and implants, drugs and pharmacy, laundry and linen, salaries, equipment reinvestment, outpatient share, occupancy. It is descriptive and has not been tested against any outcome.
- The "how similar hospitals fared" sentence uses the eleven-axis, 50-nearest set from the backtest, the only set whose link to leaving Medicare was tested.

**Plausibility bounds**

- Each measure carries a plausible range in the Ossie file. A filed value outside it is shown and marked, and left out of percentiles and twin searches. The compiler generates the flags.
- Equipment age is the one measure flagged often: 6.7% of general acute hospital-years. Those hospitals book almost no depreciation on the movable equipment line (0.3% of the equipment balance, against 8% to 9% elsewhere), so the ratio explodes. Every other measure is flagged on 1.2% of rows or fewer.

**Checks on the operations twins**

- Coverage: 2,364 of 3,231 general acute hospitals with a report from 2022 or later get a list, and 1,020 of 1,382 critical access hospitals. The rest are missing a measure or have one flagged, and the card says which.
- Sister hospitals do not dominate. On average 6.8% of a general acute hospital's twins share its home office number, and 2.9% for critical access.
- The measures are stable. With a hospital's own prior-year report left in a pool of about 2,300, it lands among the five nearest 65% of the time.

**Verified in a browser:** home, search, a general acute card, a critical access card, a psychiatric hospital (no twin list), Hahnemann (left Medicare, no twin list), a hospital missing a twin measure, a flagged value, the comparison overlay, the drawer, the year slider, and phone width. No console errors. Screenshots could not be taken in the preview pane, so the visual design has been checked by structure and measurement, and has not been looked at.

**Open**

- Site data is 35 MB of JSON across 59 files, the largest 3.2 MB (Texas). It is git-ignored for now. Publishing on GitHub Pages means either committing it or building it elsewhere.
- Supply and drug shares are not adjusted for case mix. The case mix index is in the Medicare impact file, which is not loaded.
- Hospitals that left Medicare before 2022 get no twin list. Their last full-year report could be used for one.
- No scroll-driven motion yet. The transitions are the radar morph, the sliding percentile dots and the drawer.
- Copy was reviewed with the Clarity skill and the house rules.

## Supply spend benchmark (2026-11-10)

George found the first site "just numbers". The rebuild answers one question per hospital: where does it spend more than comparable hospitals, by how much, is it getting better, and who closed a gap like it.

- **Case mix** (`int_case_mix`): estimated from Medicare inpatient discharges by hospital and DRG, 2013 to 2024, by weighting each DRG at its national average payment. Correlation with CMS's official FY2025 index: 0.88 overall, 0.97 for hospitals with 2,000+ cases. Case mix explains 34% of the variation in supply cost per adjusted discharge, 8% for drugs, 13% for blood.
- **Peers**: the 25 nearest general acute hospitals (or critical access) in the same year on beds, residents per bed, outpatient share, Medicaid share, rural or urban, and case mix. Peer medians explain 55% of the variation in supply cost per adjusted discharge, 34% for drugs and 39% for blood, against near zero for a plain national median. Linen (3%) and equipment reinvestment (0%) are not explained by structure: they reflect operating and capital choices.
- **Gap**: unit cost minus peer median, times volume, in dollars and in points of margin on net patient revenue.
- **Turnarounds**: for a hospital 15%+ above peers, how many of the 40 most similar hospitals that were once that far above were within 5% three years later, and three examples. Across all such episodes the rate is 15% to 21% depending on category.
- **2023, general acute, gaps beyond the booking-difference bounds excluded**: hospitals above their peers spent $14.3B more on supplies and implants, $16.4B more on drugs, $0.7B on blood and $0.4B on linen. Median supply cost per adjusted discharge rose from $613 in 2011 to $928 in 2023, nominal.

Ideas from a pasted private equity memo, tested:
- Margin points and dollar gaps: adopted.
- Supply cost growth against volume growth: covered by the trajectory, which is relative to peers and so nets out market price inflation.
- "Rented DME on Worksheet A line 66" and "lease drag": not in the data. Line 66 is physical therapy, and rentals are not reported separately.
- Accounts payable stretch and inventory release: inventory is on the balance sheet but cash and payables are pooled at the parent for most system hospitals, so it is unreliable.
- Recall warranty recovery per hospital: no public data links devices to hospitals.
- Enterprise value at an exit multiple: applies only to investor-owned hospitals, and the multiple would be invented. Not shown.

## Transplant programs (2026-11-10)

Section `#/transplant`, built on the shared architecture: `dbt/models/transplant/fct_transplant_program_year.sql`, `metrics/transplant.ossie.yaml`, `export/export_transplant.py`, `site/sections/transplant.js`.

- 786 programs across seven organs, 2011 to 2024, from Worksheet D-4. Line 75 always carries the transplant total, so its 2022+ sublines are not added again. 263 of about 9,000 program-years do not balance acquired against disposed organs (warning test).
- Median acquisition cost per organ transplanted, 2011 to 2024, nominal: kidney $79,800 to $136,600 (+71%), heart $101,000 to $243,000, lung $83,020 to $213,600.
- Peers: the 10 programs of the same organ and year most alike on volume, share transplanted here, share bought from procurement organizations, living-donor share, beds and teaching. Peer medians explain 33% of the variation in log cost per usable organ for kidney (8% for the organ-year median), 37% for liver, 44% for heart, 42% for lung, 45% for pancreas.
- 2024: programs above their peers spent $909M more across the five main organs. The kidney programs furthest above their peers in dollars are in California (UCSF, Keck USC, Cedars-Sinai), which points at regional procurement organization costs.
- Each card shows the Medicare share of usable organs, since Medicare reimburses its share of acquisition cost and the rest falls on other payers.

**Procurement organizations (2026-11-11).** `ingest/fetch_opo.py` loads the CMS OPO performance workbook (tiers by data year 2019 to 2023, the county-to-OPO service area list) and the OPO cost reports (form CMS-216-94, 2019 on, loaded but not yet modeled). `dim_transplant_hospital_opo` maps 254 of 255 transplant hospitals to their OPO through the county on their cost report, with a small documented alias seed for misspellings and renamed counties. Reproduced by `python probes/opo_cost_probe.py` and the OPO block in `export/export_transplant.py`.

- Kidney: which OPO serves a program accounts for about 13% of the variation in cost per usable organ between programs, after volume and organ sources (one-way random effects, 227 programs, 58 OPOs). A shuffle test agrees: the OPO grouping explains 0.39 of program-level variation against 0.25 for shuffled labels.
- Kidney programs in OneLegacy's area (Los Angeles) run about 27% above comparable programs elsewhere after shrinkage (49% before), Lifesharing (San Diego) and Texas Organ Sharing Alliance about 14%. Programs served by the Center for Organ Recovery & Education (Pittsburgh) run about 14% below.
- The federal tier does not predict cost. Programs served by tier 1 OPOs were 6% cheaper than the rest, a difference shuffled tiers produce 15% of the time.
- Liver, heart, lung and pancreas: too few programs share an OPO to separate its effect from chance.
- One OPO in the county list (DCTC, Washington DC) is absent from the tier report and shows with its code only.
- Not yet done: modeling the OPO cost reports (each OPO's own cost per organ procured and its standard acquisition charges), which would test the fee explanation directly.

## Point of view, from two personas (2026-11-11)

George's critique: the site has no point of view and no findings a PE operating partner or an operations and M&A lead would act on. The questions those personas ask, put to the benchmark (`python probes/persona_probe.py`; general acute hospitals, supplies plus drugs, peers matched on case mix):

- **Gaps are chronic, so they are worth fixing.** A hospital's gap rank correlates 0.80 with itself a year later and 0.57 five years later. Of hospitals in the top fifth above peers, half are still there five years on and 17% have reached the median.
- **The gap is material to the P&L.** In 2023 the median hospital above its peers was $9.3M over on supplies and drugs, 3.3 points of margin. For 133 of the 1,087 hospitals losing money on patient services, the gap is larger than the loss.
- **The biggest money is inside systems, against their own hospitals.** In 82 systems with five or more benchmarked hospitals, the hospital at a system's 75th percentile sits a median 34 points further above peers than the one at its 25th. Bringing each hospital to its own system's best quartile is worth $11.0B a year. HCA alone is $1.29B by that measure, though its whole range sits near or below peers. (Corrected 2026-11-11: the first run grouped systems by number and name, which split systems whose filers spell the name differently, and reported $7.2B across 65 systems.)
- **Ownership changes do not close gaps on average** (84 sold hospitals, 1.2 points better than similar unsold hospitals). Sold hospitals that started 15% or more above peers fell 19 points against 9 expected, but that rests on 31 hospitals.
- **Turnarounds are not explained by structure.** Hospitals that closed a supply gap were barely more likely than others to have been sold (3% against 2%), joined a system (6% against 5%) or grown volume (+1% against -1%). Whatever they did, it was internal.

Proposed thesis: supply cost gaps are chronic, worth margin points, and mostly an internal management problem; the largest prize is the variation inside systems that already own hospitals doing it better.

## What the industry is talking about (conference scan, 2026-11-11)

From recaps of JPM Healthcare (January 2026), HFMA Annual (June 2026), AHRMM26 (July 2026), Vizient Connections Summit and spend outlooks, ASHP Midyear (December 2025) and Kaufman Hall's monthly flash reports. Secondary sources; sessions themselves were not read.

| Theme | What is being said | Can our data answer it? |
|---|---|---|
| Non-labor expense is the squeeze | Supply expense per adjusted discharge up about 5% and drugs about 6% year to date in 2026 (Kaufman Hall); drugs up 22% at the smallest hospitals; 43% of hospitals losing money | Yes: the same unit (spend per adjusted discharge) for every hospital, every year, with peers |
| Tariffs | 82% of respondents to a Black Book survey (quoted by AHA, taken before the tariffs were set) expected tariff-related expenses to raise hospital costs 15% or more; 83% have quantified their exposure | Partly: each hospital's supply spend and margin give its sensitivity to a price shock. Import origin is not in the data |
| Medicaid cuts (2025 reconciliation law) | Provider tax limits and a $149B cut to state-directed payments over ten years, phased in from 2028; at least 37 states affected | Partly: net Medicaid revenue is on the cost report for 2,998 of 3,237 general acute hospitals (median 8.9% of net patient revenue). State-specific cut sizes would have to be a sourced or user-set assumption |
| 340B rebate pilot | Planned for January 2026, blocked by a federal court on December 29, 2025 and dropped; a revised pilot is planned for 2027 and hospitals have sued again (corrected 2026-11-12, Healthcare Dive and HFMA). Cash flow and admin cost are pharmacy leaders' top worries | Partly: 340B registry plus each hospital's drug spend. Drug-level purchases are not public |
| Purchased services | Called the largest untapped savings area (20% to 25% of expense); Vizient projects 4.7% inflation | Weak: only linen and contract labor are visible as lines |
| System standardization | SKU rationalization and contract harmonization across integrated systems | Yes: the within-system variation finding |
| PE: "can we run it better once we own it?" | Deal counts falling; 25+ states reviewing healthcare transactions | Yes: the acquisition test (no effect on average; possible effect for high-cost hospitals, 31 cases) |

**Implication.** The point of view should be the squeeze itself: 2026 to 2028 brings non-labor inflation, a tariff shock and Medicaid cuts at once. For each hospital: how exposed is it, how much margin does it have, and how much of the hit could closing its supply and drug gap (against outside peers and against its own sister hospitals) offset? That one question serves both personas. Shock sizes become reader-set assumptions, shown as such, as the project's rules already require for modeled inputs.

## Margin squeeze: built (2026-11-11)

The site now leads with the squeeze. Stress test on each general acute hospital's latest full-year cost report (2024 for 3,055 hospitals; 2,816 with every input), revenue, volume and costs held as filed. Default assumptions: supplies +5%, drugs +6% (Kaufman Hall, through June 2026), tariffs 0% (range to 15%), Medicaid net revenue -10% (scenario for the 2025 reconciliation law), half of the supply and drug gap closed.

- The defaults take $24.5B a year out of patient services margins, a median 1.65 points per hospital (90th percentile 3.0).
- 1,473 hospitals are already below zero on patient services (that margin leaves out non-operating income). Of the 1,343 above zero, 147 go negative. Closing half the supply and drug gap against peers covers it for 43; for 56 it is not enough; 48 have no measurable gap.
- Hospitals above their peers on supplies and drugs are $25.3B over in 2024. Within systems, 77 systems with five or more benchmarked hospitals would save $12.3B a year by bringing each hospital to its own best quartile (HCA $1.49B, AdventHealth $501M, BJC $487M, Trinity $450M, Tenet $401M). Peer and system figures overlap.
- 1,256 current hospitals are likely 340B-eligible by the cost-report test. HRSA's participation list could not be downloaded.
- Checks: browser scenario math reproduces the export exactly at defaults; five hospitals' inputs match the warehouse field for field (080001, 020001, 450044, 330101, 050454).

Limits: one uniform Medicaid cut for every state; the price shock applies to own spend and the gap stays in today's dollars; purchased services are not visible.

## Point of view, phase 2 (2026-11-11)

George found the tabs a data dump. A pasted critique proposed an "M&A synergy myth" lead and persona archetypes; tested against the data, the synergy framing failed (buyers of high-gap hospitals closed more of the gap than expected, 31 cases) and George rejected the archetype names. What held:

- **Systems barely standardize supply cost.** For 77 systems with 5+ benchmarked hospitals, the median spread between a system's 25th and 75th percentile hospital is 37 points against peers; 300 random regroupings of the same 919 hospitals into same-size groups give 38 (31% of draws as tight). Supplies alone: 43 against 49 (3% as tight). Drugs: 47 against 49 (16%). 75% of the variance in the combined gap lies within systems.
- **Below zero with a large gap:** 444 hospitals are below zero on patient care and 15%+ above peers, $13.2B above peers in total; 188 stay below zero after other income.
- **The gap helps more against prices than against Medicaid.** At default prices alone, 65 hospitals go below zero and closing half the gap covers 26 (40%); a 10% Medicaid cut alone sends 80 below zero and covers 26 (32%); a 30% cut, 223 and 51 (23%).
- **Categories:** 537 benchmarked hospitals have supplies and drugs pointing opposite ways by 15%+ each, often drugs low and supplies high (common across HCA), which usually reflects where cost is booked.

## Peer match quality (2026-11-11)

A pasted critique argued the within-system spread might be peer-matching error: flagships with no close peers, transplant and infusion drug volume, regional costs. Tested in `probes/peer_quality_probe.py` (2024, 1,978 hospitals with a combined gap):

- **Sparse corners: not a problem.** The matching features explain 1% of the remaining gap variance (supplies 0.7%, drugs 2.2%). Hospitals in the fifth with the most distant peers (40% major teaching) have the same width of gaps as the closest fifth (middle half 0.49 against 0.47). Major teaching hospitals look like everyone else (median +6% against +7%).
- **Service lines: real for drugs.** Transplant hospitals run a median +17% on drugs against -1% for others (172 hospitals); supplies +9% against +4%. High outpatient share adds little (+4% against 0% on drugs).
- **Geography: real for drugs.** 12.6% of drug gap variance lies between states, against 2.4% for random state labels; supplies 4.6% against 2.5%. Sister hospitals mostly share a state, so this makes systems look more alike, not less.
- **The thesis, on well-matched hospitals only** (closest 80% by peer distance, no transplant program, not major teaching; 54 systems, 587 hospitals): combined spread 35 points against 38 random, now tighter than chance (2% of draws as tight); supplies 43 against 47; drugs 48 against 50. Systems are a little more alike than random groups once flagships are set aside, and most of the variation is still within systems.

## Drug peers stratified by region and transplant (2026-11-11)

Acting on the peer-quality findings, drug peers now come only from hospitals in the same census region with the same transplant status (`export/benchmark.py`). After the rebuild:

- Transplant hospitals' drug premium fell from +17% to +6%; drug variance between states from 12.6% to 8.2% (2.5% by chance).
- System test on the combined gap: 38 points against 37.5 random (62% of draws as tight); among well-matched hospitals 37 against 37.5. Line by line systems are tighter than chance (supplies 41 against 48; drugs 47 against 49, and 40 against 47 among well-matched hospitals). Supplies and drug gaps are nearly uncorrelated within systems (0.10) and system means are uncorrelated across the two lines (-0.04), so line-level house styles cancel on the total.
- Squeeze at defaults: 147 go below zero (unchanged); the gap covers 49 (was 43); 31 have no gap (was 36). Below zero and 15%+ above peers: 408 (was 444); 183 after other income (was 188). System best quartile: $13.3B (was $12.3B).
- Persona probe: rank persistence 0.81 at one year, 0.58 at five; sold high-gap hospitals fell 17 points against 8 expected (31); within-system 2023 by this method $11.3B across 83 systems.

## 340B participation and drug peers (2026-11-11)

HRSA's OPAIS export loaded (`ingest/fetch_340b.py`, `stg_340b_hospital`, `stg_340b_spell`). 1,346 current general acute hospitals participate (DSH, RRC, SCH, CAN). The old DSH proxy agreed on 1,134, missed 197 participants (mostly rural referral and sole community) and flagged 122 non-participants.

Drug gaps tracked 340B status, and not because of ownership: among nonprofit and government hospitals of the same size, participants ran 11 to 20 points higher on drugs than non-participants; for-profits (who cannot join) sat at -21%. Supplies showed no such pattern. Drug peers now also share 340B status that year. After the rebuild, non-participants and participants with under ten contract pharmacies both sit at -4% on drugs; participants with ten or more still run +12%. Thesis unchanged (combined spread 38 against 38 by chance; well-matched 36 against 37, 50 systems). Squeeze at defaults: 147 below zero, 49 covered, 42 with no gap. Below zero and 15%+ above peers: 413; 178 after other income. System best quartile $13.1B.

## Organ procurement costs and organs passed on (2026-11-12)

OPO cost reports (CMS-216-94) loaded (`fct_opo_cost_year`). Median cost per viable kidney across independent OPOs: $37,270 (2019) to $60,560 (2024), +62%; livers $39,140 to $52,140; hearts $39,030 to $45,440. In 2024 the range ran from Tennessee Donor Services ($40,690) to Life Connection of Ohio ($82,400). OPOs that spend more per kidney serve programs that pay more: rank correlation 0.39 across 24 OPOs with four or more kidney programs (3% of random pairings as high).

Organs passed on (D-4 Part IV: acquired less transplanted, research and unusable): 12,430 of 54,981 organs in 2019 (23%) to 18,783 of 72,859 in 2024 (26%); kidneys 7,937 (24%) to 12,098 (28%). These count as Medicare usable under CMS guidance; HHS OIG (OAS-25-07-124, September 2026) estimated about $380M paid over 2017 to 2022 for organs not used in Medicare transplants. The site shows the trend and each program's share, never a claim that a given organ was improper.

## Linen: in-house against outsourced, and metros (2026-11-12)

Tested two pasted theses (regional co-ops; "farm out the in-house industrial fleet") in `probes/linen_probe.py`, 2023, general acute hospitals.

- Running your own laundry is not the trap the farm-out thesis claims. After overhead allocation (Worksheet B, so the plant's capital and benefits are included), in-house laundries (linen salaries a quarter or more of direct cost, 380 hospitals) cost a median $10.95 per adjusted patient day against $11.78 for hospitals with no linen salaries (1,716). Under 150 beds it is even ($11.98 against $12.00); at 150 beds and up in-house runs 13% to 18% lower. Before allocation the gap looks larger ($6.37 against $8.47) because the plant's overheads sit elsewhere.
- Hospitals in the same metro pay nearly as differently for linen as random groups (relative spread 0.59 against 0.62; 157 CBSAs with five or more hospitals), the same pattern as systems. A local market does not equalize what hospitals pay, which is the co-op thesis's premise; the cost report cannot show who uses which vendor, so whether pooling would save money is untested.
- Not testable here: warehouse and fleet capital (not separable on A-7), carve-out economics, distributor markups.

## AHRQ systems and ownership; inventory; linen on the site (2026-11-24)

- AHRQ Compendium 2023 (`stg_ahrq_hospital`, `probes/ahrq_system_probe.py`): 1,922 of 2,080 hospitals grouped by cost-report home office sit in the same AHRQ system as the rest of their group; AHRQ places 585 more hospitals in systems that file no home office. With AHRQ's 89 systems the thesis holds: within-system spread 36 points against 39 by chance (9% of draws as tight).
- Ownership changes the level, barely the evenness. Median combined gap against peers: investor-owned systems -2.8%, Catholic -1.3%, no AHRQ system +4.8%, secular nonprofit +10.4%, public +16.2%. Within-type spread against random within that type: investor-owned 40 against 42, secular nonprofit 36 against 37, Catholic 33 against 38 (18 systems, 5% of draws as tight); too few public systems to test.
- Inventory and linen findings are on the home page; numbers live in summary.json (inventory, linen). Linen 2024: at 150+ beds in-house $9.93 against $11.96 outsourced; under 150 beds even; metros 55% against 63% random spread.

## Specialty programs matched in the peers (2026-11-24)

George asked to stamp out the caveat that a cancer or transplant flagship spends more for reasons a cost report cannot show. Program measures (dbt `int_program_mix`; `probes/program_probe.py`): CMS Provider of Services service flags (chemotherapy, burn unit, open heart surgery, shock trauma, transplant center), oncology and implant-heavy shares of Medicare discharges by DRG, radiation therapy share of cost (Worksheet A line 55), transplants per 1,000 discharges. Medicare's outpatient file covers only comprehensive APCs, so infusion volume is not available per hospital.

- Before matching, these programs explained 4.8% of the variance in log combined gaps; chemotherapy hospitals ran +6% on drugs against -3% (150+ beds), burn +26%, open heart +9% against -8% on supplies, transplant centers +12% against +3% on supplies. Hospitals with chemotherapy, burn or transplants held 87% of the dollars above peers, mostly because they are large.
- Peers now match on them (supplies: open heart, burn, trauma, transplant center, implant share; drugs: chemotherapy, burn, oncology share, radiation share). After the rebuild they explain 1.4% (supplies 1.0%, drugs 2.1%), the same order as the structure peers are matched on. Residuals: burn units still +23% on drugs (117 hospitals); outpatient share of drug charges still tracks the drug gap (rank 0.35, an upper bound because charges move with cost).
- Thesis: 84 systems, combined spread 36 points against 38 by chance (4% of draws as tight); well-matched hospitals 32 against 37 (56 systems). Systems pull their hospitals slightly closer than chance and leave them far apart; the site now says "barely more alike".
- Other numbers after the rebuild: within-system $12.9B; squeeze at defaults 147 below zero, 45 covered, 35 with no gap; 420 below zero and 15%+ above peers, 194 after other income; peers measured for 2,060 hospitals (was 1,993). Ownership levels: investor-owned -3.1%, Catholic +1.8%, secular nonprofit +11.3%, public +9.0%.

## Buyers: finances after a sale (2026-11-25)

Prompted by American Healthcare Systems (Reno; Gateway Regional, Vista Medical Center East, Wilson N. Jones). `probes/buyer_probe.py`, `export/export_buyers.py`, page `#/buyers`.

- CMS change-of-ownership records, 2019 to mid-2024: 244 sales of general acute and critical access hospitals with a full-year report before, 176 also after. Warning signs (last report before against latest after): revenue down 25%+, patient care margin down 10+ points, unpaid bills over 90 days and at least doubled, cash below zero (the last two only where no home office cost statement is filed after the sale), or termination by Medicare (none in this window).
- 11 of 176 sold hospitals (6.3%) show two or more signs; never-sold hospitals over a two-year span 1.5%. Among hospitals already losing money before: 6.7% sold against 1.4% not. Small sample; cost reports lag, so 2023 to 2024 sales are thin.
- Strongest pattern (bills and cash together): Gateway Regional under American Healthcare Systems (revenue $98.8M to $44.8M, margin -12.5% to -103.4%, unpaid bills 31 to 181 days, cash -$0.6M to -$32.1M) and Northern Louisiana Medical Center under CLHG-Ruston. Published reporting on AHS is linked on the page; other buyers show data only.
- AHS hospitals file no home office cost statement, so system analysis by home office never sees AHS as a system. Grouping by buyer legal name (LLCs per hospital) also splits operators; a buyer-to-operator crosswalk is the next step if this grows.

## Site restructure and cash held in stock (2026-11-30)

- **Structure.** Each page answers one question: Home routes, Inputs is the category view, Hospitals holds the stress test, the screen and cards, Systems alone states the system finding, then Buyers and Suppliers. The home page's duplicated lists (turnaround, 340B and uneven systems) were removed; the screen and systems pages already held them.
- **Cash held in stock** (`probes/inventory_cash_probe.py`). Days on hand measured on peer-level spend inflate days for hospitals above their peers (a median 56.5 days, $2.45B beyond it). On each hospital's own spend the median is 53.1 days and $2.66B sits beyond it, out of $18.3B. The largest ten hold 28% of that, mostly system flagships that may hold stock for sister hospitals (Jersey Shore University Medical Center at 323 days for Hackensack Meridian). 360 of 483 hospitals without a home office sit in an AHRQ system; the 121 independent hospitals hold $73M beyond the median, and among them the most-stocked quarter pays bills in 18 days of expenses against 31 for the least-stocked. Ten reports above 365 days are left off.

## Medicare's 2027 340B outpatient drug rule (2026-11-30)

- **Rule** (CMS-1850-F, 4 Nov 2026; CMS fact sheet and Federal Register 2026-22739): 340B-acquired drugs paid at ASP minus 28% instead of ASP plus 6%, $4.35B less from Medicare and $1.1B from patients; non-drug outpatient payments up 7.5%, budget neutral; remedy offset 0.5% to 2% for hospitals in Medicare before 2018; rural sole community, children's and cancer hospitals exempt.
- **Sizing** (`probes/opps_340b_probe.py`): new cells Worksheet D Part V line 73 col 5 and line 202 col 5, Worksheet E Part B line 3. At 340B hospitals Medicare pays about 1.0x cost on outpatient drugs against 0.86x on everything else (n=1,303); elsewhere drugs 0.70x, other services 0.93x. Drug payments are split out with those ratios. The cut is spread over 1,182 affected hospitals in proportion to drug payments and scaled to the $4.14B the 7.5% increase gives inside the set.
- **Result:** affected 340B hospitals lose $2.46B a year net including the remedy offset; 762 of 1,182 come out behind, a median $480K (0.13 points of margin). Others gain $1.36B. Largest: Stanford $93M, University of Kansas $45M, UCSD $40M. Switched on, 142 hospitals go below zero instead of 147, and closing half the gap covers 50 instead of 45. 121 hospitals lack the cells and count as unaffected.
- **Checked against CMS (2026-11-30):** CMS's facility-specific impact file gives each hospital's estimated 2026 and 2027 outpatient payments. Beyond the 2.3% update, the cost report estimate and CMS's correlate at 0.71 (rank 0.68) across 2,850 hospitals. Outside 340B the medians agree (+5.2% against +5.4%); inside, the cost report estimate overstates the median loss (-1.9% against -0.2%), and CMS's rural sole community flag covers about 130 hospitals the estimate treated as affected. The site now uses CMS's figures, on by default: 340B hospitals lose $3.34B a year, 651 of 1,035 affected behind; others gain $1.24B; 138 hospitals go below zero instead of 147, closing half the gap covers 45. Largest: Stanford $69M, Mass General $66M, NYU Langone $64M, Kansas $63M.

## Hospital services: in-house or contracted (2026-11-30)

- Method (`probes/purchased_services_probe.py`, export `services_facts`): the linen test applied to Worksheet A lines 6 (maintenance and repairs), 7 (plant operations, which includes utilities), 8 (linen), 9 (housekeeping) and 10 (dietary). In-house: salaries 25%+ of direct cost; contracted: salaries under 5%. Cost per adjusted patient day after overhead allocation (Worksheet B Part I), by bed band. 2024.
- Contracting rose from 2012 to 2024: housekeeping 14% to 26%, dietary 14% to 28%, maintenance 8% to 18%, plant 13% to 17%, linen 49% to 62%.
- At 100 to 249 beds, contracted maintenance costs 36% less than in-house ($47 against $73), dietary 12% less, plant 28% less. Under 100 beds contracting costs more for housekeeping (12%) and maintenance (13%). Linen runs the other way at 150+ beds.
- Year-on-year growth in cost per adjusted patient day (2023 to 2024) has a median of 2% to 4% by service, and about a third of hospitals grow 8%+ in any one year, so a single-year growth filter is not selective.
- Hospital cards and briefs show each hospital's linen, housekeeping, dietary and maintenance against the median for its bed band at its local wages (CMS wage index, 68% labor share), with the dollars above. Plant operations is left out per hospital: after allocation it carries building depreciation (Stanford showed $223M above before this rule). Hospitals choose to contract for reasons the report cannot see; the comparison is where to look before a rebid.

## Next steps

1. George reviews the squeeze version of the site (home, a card, `#/systems`, `#/screen`).
2. Decide the launch piece. Candidates: organ acquisition cost per transplant; aging equipment and falling reinvestment; recalls per device maker.
3. Decide how to publish: create the GitHub repo, and whether the site data is committed.
4. Load the case mix index and adjust the supply and drug measures.
5. Verify the parent-company list row by row.

## Device makers (2026-11-11)

Built: `ingest/fetch_devices.py`, `dbt/models/devices/`, `metrics/devices.ossie.yaml`, `export/export_devices.py`, `site/sections/makers.js` (`#/makers`, `#/makers/<maker>`). The parent list is now the dbt seed `dbt/seeds/manufacturer_parents.csv`.

**Decision each page supports.** A maker card helps a value analysis committee or supply chain lead decide how hard to question a vendor before signing or renewing: does this company recall its products more often than companies selling similar devices, is that getting better or worse, how serious are its recalls and how long do they stay open, and what does it pay physicians. The landing page leads with which makers and specialties got worse.

**Measures, and why these.**

- Exposure is product lines: 510(k) clearances plus original PMA approvals from the ten prior years. A ten-year lag fit recall counts best of the windows tried (log correlation across makers 0.72, against 0.62 to 0.67 for others). Device identifier listings were not used; they count every size.
- Recalls set against exposure are only events whose product code needs a 510(k) or PMA (74% of events), so both sides cover the same kind of product. Exempt products (much of Medline's and Cardinal's catalogs) never get a clearance and would otherwise inflate their rates.
- Recalls grow faster than product lines: the log-log slope across established makers is about 1.8. A large maker sells more units per line. A flat rate per line therefore punishes size, so peers are matched on size as well as specialty.
- Peers: the 10 established makers (20+ product lines) nearest on specialty mix (share of product lines by FDA review panel) plus half-weighted log size. Never matched on recalls. The benchmark is the peers' pooled rate. A median rate was tried and dropped: most established makers have no recalls in a given three years, so the median was often zero and fit far worse than a flat rate.
- Fit check (Poisson deviance across 168 established makers, lower is better): peers 1,031 against flat 1,155 in 2020–2022 and 1,345 against 1,688 in 2023–2025, but 1,114 against 990 in 2017–2019. The peer benchmark helps in recent years and is not uniformly better. Standardizing by specialty alone, without size, barely moved deviance from the flat rate.
- Persistence: a maker's ratio to peers correlates 0.68 to 0.76 between adjacent three-year windows, so the level is a stable trait. Its change does not carry forward (correlation -0.24 between successive changes), so direction is described and never projected.
- Direction: a test on the change in the log ratio of a maker's rate to its peers' rate, 2023–2025 against 2020–2022, with the peers' own counts in the variance (1/o1 + 1/o2 + 1/P1 + 1/P2), run again with the maker's largest peer left out. A maker is called worse or better only when both runs give p < 0.05 the same way. An earlier version treated the peers' expected count as exact and flagged 13 of 39 makers; with peer uncertainty, 10 of 35 pass the single test and 9 survive both. Worse: Beckman Coulter, Getinge, Olympus, Philips. Better: W. L. Gore, Roche, Teleflex, Siemens Healthineers, Medtronic. Siemens Healthineers' largest peer is Philips; its improvement holds with Philips left out.
- Clearance holder check: the share of a maker's recalled products citing a 510(k) that was cleared under a name matched to the same maker. Below 50% its product lines are undercounted, so no ratio is shown (11 makers, including Medline at 21%, Cardinal Health, Steris, Conmed and DiaSorin). Between 50% and 70% the card says the rate may be overstated (Zimmer Biomet 67%). Getinge, whose 7.3× is the highest ratio, passes at 87%.
- Class I: complete from 2013. The industry-wide class I share rose from 6% of events in 2013 (3% at its 2016 low) to 13% in 2025 while total events fell from 1,227 to 946. Some of that may be a change in how FDA classifies, so a maker's class I share is compared with all established makers in the same years. Class I ratios do not persist between windows (correlations 0.19 to 0.65 on 8 to 15 makers), so the cards show class I counts and shares and make no class I direction claim.
- Duration: share of events closed (all products terminated by FDA) within two years, among events begun at least two years before the file date, against the same share for all established makers (36%). Open events count as not closed.
- Payments: Open Payments general and research totals for the parent's reporting entities, 2019 to 2025. Amounts are split by payment type, not by recipient type, so they cover physicians, other practitioners and teaching hospitals together.

**Key numbers.** 22,706 recall events kept and reconciled to the bulk file and FDA's download index (59,705 products). 112 maker cards (10+ recall events since 2016); 61 have a peer benchmark and 39 a ratio in the latest window. Specialties where both recall events and the rate per 100 product lines rose, 2017–2019 to 2023–2025: anesthesiology 51 to 74 events (3.6 to 9.8), neurology 49 to 74 (5.2 to 8.0), gastroenterology and urology 78 to 102 (4.5 to 5.6), general and plastic surgery 112 to 131 (4.2 to 4.9). Hematology and immunology had higher rates on fewer events, because product lines shrank, so they are left off the page.

**Parent list.** 71 rows, now token-bounded with an exclude column. Reading every name each pattern caught across recalls, clearances and payments found real over-matches: `^ROCHE` took Rochester Medical, `^BIOMET` took Biometrix and others, Siemens took its sold hearing-aid business, `^INVIVO` took InVivo Therapeutics, Bausch Health and Alcon pharma were in device payments. Acquired firms whose clearances current parents' recalls cite (Hospira, Gambro, Dade Behring, Osteonics, Kendall and others) were added; this moved k-number agreement between recall firm and clearance holder from 66% to 72% and the log fit from 0.70 to 0.76. 36 rows remain "from memory" and each card that rests on one says so. Fresenius is split into Fresenius Medical Care and Fresenius Kabi. Quidel and Ortho are grouped as QuidelOrtho. Varian is kept apart from Siemens Healthineers. A dbt test requires every top-50 maker to be seeded; the SQL cleaning reproduces the probe's Python cleaning on every name.

**Limits.**

- Recalls cannot be tied to hospitals. FDA publishes distribution patterns, not buyers.
- Product lines are a weak proxy for units sold; the size match handles part of it, not all.
- 51 card makers have too few clearances under the matched names to benchmark (mostly makers whose clearances sit under acquired or private-label names, plus software and lab reagent firms). They get counts only.
- Ownership is today's parent; history is not modeled. ZimVie (Zimmer Biomet's 2022 dental and spine spin-off) and Solventum (3M's health care spin-off) are not split out.
- Open Payments entities of companies that also sell drugs include drug payments.
- Multiple testing: 35 makers tested. At p < 0.05 about two flags could be chance; requiring both runs to agree reduces that.
- Only recalls of products that need a clearance are set against product lines (74% of events). Cards show both counts.
