# Handoff notes

For whoever picks this up next, human or model. `SCOPING.md` has the findings and their numbers. This file has the rules those findings imply, the traps already hit, and specs for the next pieces of work.

## State on 2026-11-11

- The site's point of view (phase 2, rule 35): hospitals in one system spend about as differently as random groups, so the money is inside systems; the 2026 to 2028 squeeze makes it matter. WORKLOG.md has the build log; SITE_SUMMARY.md describes every page. Home page, a verdict panel on each general acute card, `#/systems` and `#/screen`. Mart `fct_hospital_squeeze`, export `export/export_squeeze.py`, scenario math `site/sections/squeeze-math.js`.

- Pipeline: `ingest/fetch.py` (summary, hcris, provider, drg), `ingest/fetch_opo.py`, `ingest/fetch_devices.py` into DuckDB via dbt. `./build.sh` runs the metric check, dbt build (2 expected warnings: Worksheet A lines that do not foot, transplant organs that do not balance) and every site data export.
- Site sections: hospitals (home, `#/<ccn>`), `#/screen`, `#/systems`, `#/transplant`, `#/makers`.
- Marts: `fct_hospital_year`, `hospital_card_metrics` (generated from the Ossie file), `dim_hospital_exit`, `fct_supply_spend`. Benchmark engine: `export/benchmark.py`.
- Site: `site/`, static, no build step. Works end to end. George has started reviewing it and his first three notes are applied (see Site design below).
- Not published. No GitHub remote. Publishing needs George's go-ahead.

## Rules that are settled. Do not relitigate without new data.

**Reading cost reports**
1. Values are as filed. Flag implausible ones, never drop or fix them. Bounds live in the Ossie file.
2. Worksheet A: read column 7 and sum sublines (line 73 includes 73.01 and so on).
3. Worksheet G balance sheet lines: sum all four fund columns.
4. Any per-day ratio divides by the report's own `period_days`, never 365.
5. Cash and most balance sheet ratios are comparable only among hospitals with no home office. Movable equipment balances are comparable for everyone.
6. Hospitals book the same cost on different lines. Use the combined measures (supplies + implants + central supply; drugs + pharmacy).
7. The raw and summary cost report files are different snapshots. Join on provider and period.

**Exits**
8. Say "left Medicare". CMS code 01 covers both merger and closure, and only 82 of 650 since 2016 can be resolved.
9. The exit label is mostly real distress (median margin -13.9%, occupancy 28% before exit). It is not mostly healthy acquisitions.

**Look-alikes**
10. Two lists, kept apart. "Runs like it" (seven operations measures plus beds) is descriptive and untested. "How similar hospitals fared" comes only from the tested eleven-axis, k=50 set.
11. Never word anything as a forecast for a named hospital. In testing, more than nine in ten of the highest-ranked hospitals stayed in Medicare.
12. Backtest years already used: 2016 (tuning), 2018, 2019, 2020, 2021, 2022. **Only 2017 is clean.** Any change to axes, weights or k gets scored once on 2017, and the write-up says so.
13. Twins match a plain logistic regression and do not beat it. The case for them is that they can be shown.

**Suppliers and recalls**
14. Count recalls by event (22,706), not by record (59,705). Class comes from the enforcement file.
15. Medicare DME files name billing dealers. Medicare revenue cannot be attributed to a manufacturer.
16. Recall records already carry product code and device class. Linking to device identifier records is only needed for item-level questions; if needed, try the identifier printed in the recall text first.
17. `dbt/seeds/manufacturer_parents.csv` (moved from `probes/`): every row now has a `source`. Status "checked" means the deal was confirmed in a filing or press release during the 2026-11-24 review; "company history" cites the parent's published history for well-documented deals. Camtronics reaches Merge through Emageon and AMICAS; Circon was dropped from Olympus (unconfirmed). Maker cards link the source.

**Direction**
18. Superseded in part by rule 35. George decided (2026-11-10, revised): the site is a supply spend benchmark. Each card answers "where does this hospital spend more than comparable hospitals, by how many dollars and margin points, is it getting better, and who closed a gap like it". Supply means the broad sense: supplies and implants, drugs, linen, blood, equipment (organs to come). Other measures are context. Distress modeling is parked; "left Medicare" is not shown as an outcome.
20. Benchmark peers are matched on structure (beds, teaching, outpatient share, Medicaid share, rural, and case mix), never on the spending being compared. That was the flaw in the earlier "runs like it" twins, which are gone.
21. Case mix comes from `int_case_mix`, estimated from Medicare discharges by DRG (2013 on, general acute only). It correlates 0.88 to 0.97 with CMS's official index. It explains 34% of supply cost per adjusted discharge, 8% of drugs.
22. Gaps beyond -60% or +150% of the peer median are almost always booking differences (e.g. a hospital whose drugs sit in a separate pharmacy entity). Show them with a warning and leave them out of every total.
23. Turnaround episodes drop cases where unit cost halved or doubled, or ended 40%+ on the favorable side. Before that filter, the top "turnarounds" were bookkeeping.
24. Every dollar gap is a starting point for a question, not proof of waste. Say so wherever totals appear.
25. Procurement organization effects: shown for kidney only. For other organs, too few programs share an OPO. The federal tier does not predict acquisition cost; do not imply it does.

**Margin squeeze (2026-11-11)**
26. The site's point of view is the 2026 to 2028 squeeze: how exposed each general acute hospital is, how much margin it has, and how much closing its supply and drug gap would offset. It is a stress test on each hospital's latest full-year report with revenue, volume and costs held fixed. Never call it a forecast.
27. Shock sizes are reader-set assumptions in `dbt/seeds/squeeze_assumptions.csv`, each with a source and a status (sourced default, scenario, assumption). Any scenario number on the site sits next to the sliders or says which assumptions it uses.
28. The formulas live in two places: the docstring of `export/export_squeeze.py` and `site/sections/squeeze-math.js`. Change both. The home page sets `window.__squeezeParity`; it must be true.
29. Peer gap and gap to the system's best quartile overlap. Never add them.
30. 340B is HRSA participation from the OPAIS daily export (`ingest/fetch_340b.py`, headless Chromium). The DSH eligibility proxy stays in the mart only for comparison.
31. Group systems by home office number, never by name: filers spell the same system differently, and grouping by name split systems and understated the within-system opportunity. Top 15 numbers checked: names are spelling variants of one system, except one hospital under Tenet's number (Adventist Health Sierra Vista, formerly Tenet).
32. Patient services margin leaves out non-operating income, so about half of hospitals are below zero on it. Say so wherever counts of losing hospitals appear.
33. Tariff figure: a Black Book survey (taken before the 2025 tariffs were set) quoted by AHA. Do not call it an AHA survey. The Kaufman Hall 5% and 6% are as quoted by Becker's; that page blocks automated reading, so they were not checked on the page. Kaufman Hall's free pages confirm the direction (June 2026 report) but publish the percentages only in a downloadable PDF; the slider cites both and says it is a reader-set default.
34. Latest reports older than the latest data year are mostly hospitals that closed or switched to partial-year filing; they are kept in the mart (`is_current = false`) and left off the site.

**Point of view (2026-11-11, phase 2)**
35. The site argues one thesis: hospitals in the same system spend about as differently on supplies and drugs as random groups of hospitals, so most of the gap money sits inside systems that already own a better-run hospital; the 2026 to 2028 squeeze makes it matter more. Every page opens with a claim, then the data that tests it. George rejected "data dump" pages and also rejected cute persona or archetype names: labels are plain statements of fact.
36. The thesis rests on the random-grouping test in `export/export_squeeze.py` (`system_test`, written to summary.json). If a rebuild moves it (combined spread no longer near the random figure), rewrite the headline before anything else.
37. Verdict keys: absorbs, covers, short, lean, nogap, below_gap, losing, incomplete. "Going below zero" is covers, short, lean, nogap (`turnsNegative` in `squeeze-math.js`, `TURNS` in the export). Never write "losing money" for below_gap; never put "payer mix" in a label.
38. Acquisitions are a supporting line with n = 31, not a headline. The pasted "M&A synergy myth" framing was tested and rejected: buyers of high-gap hospitals closed more of the gap than expected.
39. Before naming a system in prose, list its members and their supplies and drugs gaps. Baptist Health South Florida's spread is one flagship's drugs plus two later additions; ProMedica lists Insight Hospital under its number.
40. The home page names hospitals and systems (phase 3). Named lists exclude total margins below -50% (filing problems), opposite-sign booking for the drug list, and systems where one hospital carries half or more of the dollars. The 340B list says what a drug gap can mean and that the cost report cannot tell; it never claims leakage.
41. Drug peers are stratified by census region, transplant status and 340B status that year (benchmark.py `stratify`, `stg_340b_spell`), with region dropped where a group has under 30 hospitals; supplies are not. Within 340B, ten or more contract pharmacies still goes with a higher drug line (+12% against -4%); say so beside any 340B drug list, never claim the mechanism. The thesis is stated on the combined gap, where systems are no more alike than random; line by line they show a house style. Say both.
42. HRSA OPAIS is Blazor Server (checked 2026-11-11): no __VIEWSTATE postback is possible, so a scripted fetch needs a headless browser.

43. Contract pharmacy owners come from name patterns in `dbt/seeds/pharmacy_parents.csv`, each row with a source (company history). Unmatched names count as Other.

44. Every page must read on its own: a reader can land on any card, system or list from a link. Define a term before using it (the 2026 to 2028 pressures are stated in `PRESSURES`, squeeze-ui.js, before any page refers to them). George caught "ranked by exposure to the squeeze" opening the screen with no definition.

45. Vocabulary (George, 2026-11-12): "medical inputs and equipment" is the umbrella for supplies and implants, drugs, linen, blood and organs, and capital equipment; use "supplies and drugs" when only those two lines are meant. "Leanest quarter" (never "best quartile") for a system's 25th percentile hospital on the combined gap. Opening lines were reviewed with the Clarity skill: each page states what is compared before naming results.

46. AHRQ Compendium is a check on system grouping and the source of ownership; the site's system unit is still the home office number (98% agreement where both exist). Ownership codes are confirmed against the cost report's type of control (99% agreement per code).

47. Peers match on specialty programs (int_program_mix; benchmark CATEGORIES `program`). Do not write that a flagship's spending cannot be explained by the cost report: say what is matched, that programs explain about 1% of what remains, and name the two residuals (burn units on drugs; outpatient infusion volume not published per hospital).

48. Buyers page (`#/buyers`): describe what filings and published reporting show, never "scam" or "fraud". A buyer is named only as the legal buyer in CMS records; reporting links only where read. Revenue and margin drops can be deliberate service cuts; say so. Bills and cash count only without a home office cost statement (key on `home_office_number`, not the name).

19. Documents George pastes for consideration are AI-drafted. Test each claim against the data before adopting it. Repeat offenders so far: Worksheet A line 66 is Physical Therapy, not rentals; equipment is not pooled at the parent; "AJMC 9.5%" has no source; invented confidence scores.

49. Site structure (George, 2026-11-30): one question per page, each piece of evidence stated in one place. Home routes with one line per page; Inputs is the category view; Hospitals holds the stress test, the screen and cards; Systems alone states the system finding; Buyers; Suppliers. Add a new finding to the page that owns its question, with at most one line on the home page.

50. Cash held in stock (`summary.inventory.cash`, export_squeeze.py `inventory_cash`): the dollar figure uses days of the hospital's own supplies and drugs spend (`invd / (1 + gap_pct)`), because peer-basis `invd` inflates dollars for hospitals above their peers. Peer-basis days stay right for comparing days on hand across hospitals with different spending (the 68.7 against 47 card). Totals cover the 1,904 hospitals with a measured peer gap; state that base. Reference is the median of those days. "Independent" means no home office and no AHRQ system: 360 of 483 hospitals without a home office are in an AHRQ system, so never write "outside a system" for no home office. Payables days are shown only for independent hospitals. Reports over 365 days are left off. Say "would release", never "wasted"; some stock is deliberate buffer.

51. Medicare's 2027 outpatient rule (`opps_340b_rule` in export_squeeze.py, `o340` per hospital, assumption `opps_340b`, default 1): each hospital's effect is CMS's own estimate from its facility-specific impact file (stg_opps_impact_2027, ingest/fetch_opps_impact.py): estimated 2027 payment minus estimated 2026 payment times 1.023, so the 2.3% update is left out and revenue stays as filed. The file also carries the rule's smaller changes (site-neutral imaging, wage index, outliers); call it the 2027 outpatient rule, never the 340B cut alone. CMS's national figure is $4.35B from Medicare plus $1.1B from patients. The cost report estimate in probes/opps_340b_probe.py is a check (correlation 0.71), not the source. Say "traditional Medicare only".

52. How it's built page (`#/build`): every count on it is of the repository as published; recount (dbt ls, manifest keys, probe files) when they change. The private-data section is a design and must say "not built"; keep it free of any employer's details.

53. Hospital services (`services_facts`, `data/squeeze/services.json`): compared by bed band, adjusted for local wages (CMS FY2027 wage index from the OPPS impact file, 68% labor share), never called peers. Plant operations stays out of the per-hospital comparison because after overhead allocation it carries building depreciation. Say "contracted" or "run in-house", and "places to look before a rebid", never what switching "would save". Plant operations includes utilities; name it so.

54. One-page brief (`#/brief/<ccn>`, sections/brief.js): general acute hospitals in the stress test only. Rows under "Where to look" are measured differently and overlap; never add them or show a total. Questions are generated only from the hospital's own figures; "Who to call" names turnaround hospitals only on lines where this one is 15%+ above peers. Stress test at the sourced defaults, stated in the footer.

## Site design, as George asked for it (2026-11-10)

- He found the first look (cream background, Georgia headings, muted blue) a telltale default. Do not drift back to it.
- Palette: cool grey background, cobalt for this hospital, orange for the hospital it is compared with. The two are complements and neither means good or bad. Dark mode follows the system.
- Type: Space Grotesk for headings, IBM Plex Sans for text, IBM Plex Mono for figures, loaded from Google Fonts.
- Every number says what it is a share of, directly under its label, with no click. The phrase is the `basis` field in each metric's Ossie extension.
- He wants it engaging and data-dense but professional. Motion should mark a change of state.

## Shared architecture: one of everything, a folder per domain

Every side project (domain) plugs into the same pieces. Nobody creates a second dbt project, Ossie setup, site or warehouse.

| Piece | Shared | Per domain |
|---|---|---|
| Ingest | `ingest/fetch.py` (cost reports, provider, DRG) | `ingest/fetch_<domain>.py`, same download/manifest pattern |
| Sources | `sources/registry.yml`, `sources/manifest.json` | append entries; never rewrite others' |
| dbt | one project in `dbt/`, one profile | `dbt/models/<domain>/` for staging and marts, `dbt/models/<domain>/<domain>.yml` for tests and docs |
| Metrics | `metrics/compile.py`, pinned `ossie-schema.json` | `metrics/<domain>.ossie.yaml`; the compiler generates its dbt model |
| Export | `build.sh` runs every `export/export_*.py` | `export/export_<domain>.py` writing to `site/data/<domain>/` |
| Site | `site/index.html`, `site/app.js` (home, hospital cards, router), `site/lib.js` (helpers, scenario state), `site/styles.css` | `site/sections/<domain>.js`, one line in `site/sections/index.js`; styles appended, classes prefixed with the domain |
| Warehouse | `$HC_DATA_DIR/warehouse.duckdb` | a parallel session sets `HC_WAREHOUSE` to its own file so builds don't lock each other |

Shared keys across domains: hospital `ccn`; manufacturer parent from the dbt seed `manufacturer_parents`; year `file_year`.

Rules for a parallel session:
- Touch only your domain's files, plus one line in `site/sections/index.js`, appended registry entries, and appended CSS.
- Need a helper in `lib.js`? Append it; don't change existing ones.
- Commit on your own branch. Do not push. George merges.
- A section module exports `{ path, nav, render(app, params) }`. `render` draws into `<main>`; use `chart()` from `lib.js` so charts are disposed on navigation.
- The site's bar is the hospital benchmark: every page answers a decision question with dollars, a direction, and named comparables, not a display of numbers.

## Traps in this environment

- Bash heredocs that contain apostrophes fail in this harness. Write a script to the scratchpad and run it.
- DuckDB's Python library here is 2.0: relations have no `fetchone()`. Use `fetchall()`.
- Set `PYTHONIOENCODING=utf-8` when printing from Python.
- The installed DuckDB command line (1.1.3) cannot open the warehouse file. Query through the environment's Python.
- A seed column change needs `dbt build --full-refresh`.
- The provider and ownership-change files are Windows-1252. `fetch.py` re-encodes them.
- The preview pane times out on screenshots while it is hidden. They work once George has the pane open. Otherwise use page text and JavaScript checks.
- The browser caches `app.js`. Refetch with `cache: 'reload'` before reloading.
- Rerun any analysis twice if it involves ties or unordered queries. Row order changed a result once.

## Next work, in order

### 1. George looks at the site
Start the `hospital-cards` preview and walk through the squeeze home page, a card, a system and the screen with him. Expect design changes. Do not polish before this.

Open questions for him: state-specific Medicaid cut sizes (only a uniform percentage today); whether 340B participation is worth a browser-automation fetch of the HRSA report; whether to add purchased services (only linen and contract labor are visible).

### 2. Launch piece: recommend organ acquisition cost
Why this one: it is a complete population (about 240 transplant hospitals), the trend is large (median kidney acquisition cost per transplant $79,613 in 2011 to $135,449 in 2024), it is timely (2026 is a decertification cycle for procurement organizations), it sits squarely in George's supply interest, and the worksheet layout is verified against the form instructions.

Runner-up: aging equipment (reinvestment 7.6% to 6.7%, age 8.8 to 10.2 years). Broader audience, weaker story.

Spec:
- New mart `fct_transplant_program_year`, one row per hospital, organ and year, from Worksheet D-4. Cells are in `probes/supply_probes.py`: line 61 col 1 cost; line 62 col 2 usable organs; Part IV lines 70 to 84, col 1 living, col 2 deceased. Worksheet codes: K kidney, H heart, L liver, P lung, N pancreas, I intestine, S islet.
- Tests: organs acquired equal organs disposed of (line 74 = line 84); usable = acquired minus unusable (minus research from 2023).
- The metric is cost per usable organ, and usable includes organs passed on. Always show cost per transplant beside it.
- Mix matters: cost per usable organ correlates 0.59 with share transplanted in-house and 0.52 with share bought from procurement organizations. Compare programs only after adjusting for both, by regression within organ and year, and show the adjusted and raw figures together.
- Footnote the 2023 change to lines 61 and 62. The trend holds on a constant denominator.
- Still to open: the procurement organizations' own cost reports, and a map from each program to the organization that serves it. The piece can launch without them.

### 3. Case mix adjustment for supply and drug measures
- Source: the Medicare inpatient rule impact file (located, not loaded) carries a case mix index per hospital per year. Critical access hospitals are not in it.
- First test whether it matters: regress supply share and drug share on case mix index within year. If it explains under about 5% of variance, stop and say so on the card.
- If it matters: keep the raw measures and add "relative to case mix" versions as separate Ossie metrics. Do not replace anything.
- Then rerun the operations twins and the two checks in `export/export_hospitals.py`.

### 4. Twin lists for hospitals that left before 2022
Use each one's last full-year report as the query. Small change in `export/export_hospitals.py`. Hahnemann then gets a list.

### 5. Publishing, when George says go
- `site/data/` is 35 MB and git-ignored. Recommend an orphan `gh-pages` branch that the build force-pushes, so history does not grow by 35 MB a refresh.
- Per memory, `gh` is not logged in but SSH push works. Creating the repo and enabling Pages are his actions or need his explicit yes.
- Before publishing: verify the parent list, and reread every sentence that names a hospital.

### 6. Smaller items
- Shrink site data by storing per-year arrays once per card (currently repeated keys).
- dbt hygiene: declared sources with freshness, a contract on `fct_hospital_year`, unit tests for subline summing and report selection.
- Scroll-driven motion (GSAP) only after the design is approved.
- If distress is ever reopened: falling discharges is the one feature that added signal, and state layoff notices are the one untested label source.
