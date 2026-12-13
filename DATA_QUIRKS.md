# Data quirks

Traps found in the public data. Each was found the hard way; check here before trusting a surprising number.

## Medicare cost reports (HCRIS 2552-10)

**Joins and record numbers**
- **Two snapshots, two record numbers.** The CMS cost report summary file and the raw HCRIS files are separate snapshots, and for recent reports their record numbers differ. Join raw worksheet cells to a hospital-year on provider and reporting period (`stg_hcris_rpt`). Joining on the summary record number silently dropped about 40% of 2024 reports.

**Where costs are booked**
- **Supplies.** Worksheet A lines 14, 71 and 72 hold only the supplies a hospital chooses to book there; many leave supplies in the operating room, cath lab or other departments. These lines hold a median 52% of non-salary clinical cost (column 2, lines 14, 15 and 30 to 117), with a 10th to 90th percentile range of 32% to 71%. Any gap on these lines needs confirming on a measure that does not depend on booking.
- **Blood.** About half of general acute hospitals (49% in 2024) report no cost on the blood lines (Worksheet A whole blood and packed red cells, blood storage and processing); they book blood in the laboratory or supplies. Blood cost per case cannot rank hospitals by blood use. A shortage-exposure measure has to come from what hospitals treat (transfusion-heavy procedures), not from these lines.
- **Maintenance.** Many hospitals report maintenance (line 6) together with plant operations (line 7). Compare the two combined.
- **Allocated cost.** Allocation can reverse a comparison. Contracted dietary looks cheaper than in-house only after overhead allocation (Worksheet B); on direct cost it is 4% to 5% dearer.
- **Per patient day for space-driven services.** Housekeeping cost follows floor space and hours served, not patient days. When volume falls, cost per adjusted patient day rises with no change in the service. Use the line's own Worksheet B-1 allocation statistic (or total dollars) as the denominator, and check that the statistic itself is steady over the window.
- **The allocation statistic can change with the vendor.** The dietary statistic on Worksheet B-1 (meals served, or patient days) fell about 6% at hospitals that contracted dietary out, against peers, because contractors count meals differently. Before using a B-1 statistic as a denominator around a change, test whether the change moved the statistic.
- **Outsourcing rarely comes alone.** Hospitals that contracted out housekeeping also cut total payroll about 9% against peers, and about a third contracted out dietary in the same year. A switch in one line is often a wider restructuring; report single-line and combined switches apart.
- **"Contracted" can mean a sister company.** A department with no salaries may be staffed by a related organization in the same system. Worksheet A-8-1 lists costs from related organizations by cost center (column 1 is the Worksheet A line). About 12% of nonprofit hospitals that dropped housekeeping salaries moved most of the line to a related organization; check A-8-1 before calling a switch outsourcing.

**Margins and balance sheets**
- **Hospitals with home offices.** For system hospitals, cash and payables can sit with the parent: days of cash read near zero, and leaving a chain moves payables onto the hospital's own books. Compute days of cash only for hospitals without a home office.
- **Hospital books are not company accounts.** Cost-report margins leave out interest, taxes and unallocated corporate cost, so investor-owned chains show hospital margins well above their reported company margins. Compare changes, not levels.
- **Public hospitals.** County and state hospitals often book tax support and public funding outside patient revenue. 118 general acute hospitals show patient-care margins below −50%; flag them and do not rank them.

**Filing errors and filing changes**
- **Equipment purchases.** Some reports carry filing errors, such as $2.99B of purchases on a $0.41B opening balance. Trim purchases above three times the opening balance, or above $50M with no opening balance.
- **Outpatient share.** Jumps of more than 15 points from one year to the next are usually filing changes (for example 0.04 to 0.59). Exclude those hospital-years from gaps and turnarounds.
- **Implants (Worksheet D).** Medicare's own cost of implants charged to patients is on Worksheet D-3 (inpatient, line 72 column 3) and Worksheet D Part V (outpatient, line 72 column 5). It is cost derived from charges times the line's cost-to-charge ratio.

- Pattern, "the purchase that was a takeover": when a hospital changes owner, the new owner can book the equipment it takes on as movable equipment purchases on Worksheet A-7 (one hospital: opening balance $19M, closing $594M, $575M of "purchases"). Purchases above total acquisitions (col 2 over col 4) are filing errors (one hospital reported $3.0B while its balance fell). Together they put 2024's summed purchases about $5B above the clean figure. Detect: drop years within one of a change of ownership, purchases over three times the opening balance, an opening balance under a tenth of the closing one, and col 2 above col 4 (probes/equipment_probe.py).
- Pattern, "the check that checks itself": operating expense on Worksheet G-3 line 4 is carried from the Worksheet A line 200 total, so comparing the two always agrees (median gap 0.0%) and cannot validate a spending breakdown. A gap of more than 10% marks a filing error instead (one report: Worksheet A total 12.6 times operating expense). Detect: before using two cost-report lines as a reconciliation, check whether the form fills one from the other.
- Pattern, "two ratios sharing a term": regressing purchases over last year's operating expense on last year's margin builds in a link, since a one-off cost spike lowers both. Scale the outcome by something the margin does not contain (the hospital's average spending) before reading the slope; here it fell from 2.9 to 1.7 cents per dollar.
## Medicare discharges and services
- Procedure-family volumes are highly collinear across hospitals (large hospitals do everything). Fitting per-family cost weights from hospital totals identifies size, not per-procedure intensity: implied weights come out at $0 or 5x plausible. Take weights from outside the fit.
- **Fee-for-service only.** MS-DRG (inpatient) and APC (outpatient) volumes are traditional Medicare. Kaiser hospitals and some public hospitals see few such patients (fee-for-service discharges under 2.5% of adjusted discharges), so Medicare-based case mix describes them poorly.
- **Small cells suppressed.** CMS suppresses DRG cells under 11 discharges, so small hospitals are partly or wholly missing.
- **Snapshot flags.** 340B registration and Provider of Services program flags are current snapshots; applying them to past years is an approximation.

- CMS's IPPS AOR file gives device charges per MS-DRG, but by grouper version: weight each claims year with a matching version (V41 fits 2020-2023 far better than V42, which renumbered stents to 321/322 and defibrillators to 275-277). Never let an unmatched DRG default to zero.
- Suppressed DRG cells (<11) understate small hospitals' volume and are device-heavy; scale by S-3 line 14 column 13 Medicare discharges over DRG-file discharges, and expect a residual size gradient.
- A line-72 implant cost-to-charge ratio above 0.8 (Aspirus Wausau 2.06 in 2023) is a filing problem.
- Pattern, "the volume that vanished into new codes": when CMS splits MS-DRGs at the start of a fiscal year (October), the calendar-year Inpatient by Provider and Service file spreads that year's October to December cases over the new DRG cells, most of them under the 11-case cut. Spinal fusion in 2024 claims: unchanged neck fusion DRGs 471-473 +3%, split DRGs 453-455 and 459-460 -31%, the new FY2025 DRGs only 4,412 visible cases where about 15K were due; the group looks 20% smaller than it is. Detect: before ageing or trending a DRG group across a grouper change, compare DRGs in the group that did not change; use the prior year or the unchanged DRGs' ratio (probes/bundle_implant_probe.py).

## Transplant (Worksheet D-4)
- **2015 misfilings.** Six 2015 program-year reports list tens of thousands of organs passed on against dozens acquired. Drop program-years where organs passed on exceed organs acquired.
- **Children's hospitals.** These carry provider numbers XX3300 to XX3399 and should not be benchmarked against adult programs.
- **Passed-on organs.** Lines 76 to 79 show where they went (another center or a procurement organization), and column 3 shows the revenue received.

## FDA devices
- **Recall rates.** A maker's product lines counted from ten years of clearances miss older products still on sale, from 87% of the cited clearances at ICU Medical to 33% at Baxter. Recall rates per product line are not comparable across makers.
- **Kit recalls.** Class I recalls of kits and trays (Medline, for example) often pass on a component maker's recall, so one problem appears more than once.

## AHRQ, home office and ownership
- **System membership.** The home office number misses some system members (Northside, Emory Midtown and UT Southwestern appear independent). Use AHRQ's Compendium (2023) for system membership.
- **Public takeovers.** These are recorded as ownership changes. Use the cost report's control type (7 to 13 is governmental) to separate them.

## Hospital price transparency files (CMS standard charges, v2)
- Discovery: CommonSpirit and Providence publish system-level `cms-hpt.txt` indexes; HCA (bot checkpoint), AdventHealth (access denied), Ascension, Tenet and Trinity do not answer at their root domains. CommonSpirit's file names carry the hospital's EIN and NPI.
- Several locations can share one file (Arizona General Mesa and Laveen are identical); de-duplicate by file before counting hospitals.
- Implant items are mostly labelled with Medicare device-category descriptors ("JOINT DVC (IMP)", "LEAD PMKR") or the C-code itself, not brand or model. A C-code covers a family (C1776 is any implantable joint device), so category medians are coarse; about 37% of implant items fall into a named category.
- Gross charges for the same description differ across hospitals (median 4.2x from lowest to highest within CommonSpirit), so chargemasters are hospital-specific; convert to cost with each hospital's own implant cost-to-charge ratio before comparing.
- Numbers arrive as strings or numbers in the same field ("663.04" and 8265); parse both.
- Commercial "case rate" rows for device-heavy MS-DRGs looked like implant carve-outs (CommonSpirit TAVR at a median 0.39x what Medicare pays the same hospital, pacemakers 0.54x). Split by payer, they are not: national carriers pay well above Medicare on every device-heavy DRG (about 2.5x on DRG 470 against 2024 Medicare, rates in use), and the low rates come from Medi-Cal plans and medical groups that pay largely by capitation (see "commercial in name only" below). Check payer mix before reading a low DRG rate as a carve-out (probes/hpt_drg_rates_probe.py).
- Pattern, "a price that is really a ratio": an item's acquisition cost estimated as gross charge x the hospital's cost-to-charge ratio inherits the ratio's noise. Within CommonSpirit, gross charges for the same item barely differ (25th-75th percentile 0.88-1.00), so a hospital "price index" built this way correlates 0.78 with its implant cost-to-charge ratio and says little about what it paid. Detect: correlate any CCR-based price with the CCR itself; if high, the comparison is the ratio. Chargemasters are not invoices.
- Implant cost-to-charge ratios below about 0.15 (Woodland Heights 0.059, Mercy Gilbert 0.089) imply 7x to 17x markups and usually mean part of implant cost is booked elsewhere; anything divided by them explodes (commercial payment 14x cost).
- Pattern, "a rate nobody paid": many rows carry a note such as "No services performed during 12-month lookback period." The figure is a contract term the payer never used at that hospital in the year. They are 31% of CommonSpirit's commercial DRG dollar rates (none of Providence's); for national and Blue carriers' DRG 470 (hip and knee replacement) rates at CommonSpirit they are more than half, at a median 1.26x Medicare against 2.46x for rates in use (probes/hpt_field_guide_probe.py). Detect: search payer notes for "lookback" or "no services"; report them apart from rates that were used.
- Pattern, "one figure, many payers": the same dollar amount for the same DRG across four or more unrelated payers at one hospital (Sequoia lists $1,431.86 for Kaiser, Humana, Aetna Medicare and a Health Net commercial plan) is a default or a component, not a negotiated price. Detect: count payers per (file, DRG, dollar amount). Across both systems 30% of payer DRG rates carry such a figure, almost all Medicare Advantage; for commercial plans it is 2%.
- Pattern, "commercial in name only": in California, Medi-Cal managed care plans (LA Care, IEHP, Molina) and delegated medical groups (DHMG, HCLA, PrimeCare, Medcore) appear under "Commercial" plan names. Their DRG rate is a fraction of a full case (CommonSpirit, DRG 470: median 0.28x Medicare against 2024 claims, against 2.46x for national and Blue carriers in both systems). Medicaid plans usually pay below Medicare and medical groups may be capitated; the files do not say which. Detect: classify payers before averaging; read any rate below 0.7x Medicare as a partial or public-program rate first (probes/hpt_field_guide_probe.py).
- When a hospital's Medicare DRG cell is suppressed, its Medicare payment level across all its DRGs (against the national average for the same DRGs) times the national DRG payment estimates the missing figure well: median 0.97x the actual where both exist, middle half 0.93 to 1.00 (probes/hpt_joint_probe.py).
- Pattern, "the name that matches the wrong hospital": price files carry no state or CCN, and system hospitals share words (St. Joseph, St. Luke's, Providence, Covenant). Matching location names against all hospitals sent Texas files to Pennsylvania and Kentucky and pooled three California hospitals under one CCN. Detect: limit candidates to the system's own hospitals (AHRQ Compendium), list any CCN claimed by two or more files, and check every match by name, city and state; reject rather than guess (probes/hpt_match.py).
- Pattern, "one carrier, many products": a carrier's commercial rows span PPO, HMO, individual-market and joint-venture products (Anthem Vivity), which differ by 1.3x or more at the same hospital. Compare like products before comparing carriers.
- A carrier's DRG rates at one hospital are usually one base rate times the DRG weight: its gap to other carriers barely moves across DRGs (log SD 0.015). Results by DRG at the same hospitals are one result, not several.
- Pattern, "a low figure that repeats across payers": CommonSpirit's Medicare Advantage DRG rates sit at about 0.2x what traditional Medicare pays the same hospital (DRG 470 median 0.21x; Providence 1.03x), with about three distinct figures shared by around ten plans per file, and half of CommonSpirit's commercial DRG 470 rates below 0.7x Medicare equal one of those figures on the same file to the cent (rates in use; none match a figure from another file). Whatever it covers, it is not a full payment for the stay. Detect: check that Medicare Advantage rates sit near 1.0x Medicare before trusting a Medicare benchmark, and compare commercial figures with Medicare Advantage figures on the same file.
- Pattern, "pooled across systems, the mix is the result": one system files placeholder and low repeated figures under commercial, the other does not, so a pooled median moves with each filter mainly because the mix of systems shifts (1.68x for every commercial row; national and Blue carriers 2.46x in each system). Compare systems separately, and count hospitals as well as rows, before pooling.

## Outpatient payment files (OPPS)
- Pattern, "codes that are not procedures": the OPPS CPT cost statistics list complexity-adjusted comprehensive APC pseudo-codes (3320R, 2251X) beside real HCPCS codes, with their own frequencies. They have no device offset in Addendum P, so averaging offsets within an APC by frequency counts them as $0 and understates device-heavy APCs (APC 5224 by about half, 5194 by 21%). Detect: drop codes of four digits plus a letter other than T before weighting. APC codes in that file carry a suffix ("5115O"); strip it before joining to provider files.

## Drug makers, shortages and Part B prices
- Pattern, "the history that is not published": FDA's drug shortage database offers only the current list for download (the historical download link is hidden on the public site), and openFDA's shortage endpoint keeps almost no resolved entries (59 of 1,599 rows), so any count of past shortages from either is survivors only. Detect: tabulate status by posting year. Rebuild history from dated captures of FDA's shortage page (Internet Archive, monthly since June 2014, with gaps) and say how many captures each year has (probes/drug_fragility_probe.py).
- Pattern, "the hospital drug with no billing code": the ASP NDC-HCPCS crosswalk lists only drugs with their own Part B code. Many operating room and ICU injectables (rocuronium, vecuronium, dexmedetomidine, ketamine, sodium bicarbonate, most IV fluids and electrolytes) are packaged into the procedure and never appear, so a Part B universe catches under half of the injectables FDA lists as short. Detect: match the shortage list to the universe and print what falls out.
- Pattern, "a labeler is not a maker": relabelers and distributors carry their own labeler codes on NDCs made under someone else's application, and companies under one owner file under several names (Hospira and Pharmacia under Pfizer; Luitpold renamed American Regent). Count application holders behind the NDCs (the NDC directory gives the application, the Orange Book its holder) and collapse known parents. Even then a holder may use a contract plant shared with others, so a count of holders overstates independent sources.
- Pattern, "a generic in name only": a molecule can have an approved generic application in the Orange Book that was never launched, leaving one brand on the market. Defining "generic" by approval puts single-source brands into the one-maker group. Require a generic NDC actually listed that year.
- The ASP crosswalk zips also hold COVID-19, PrEP, NOC, AWP and OPPS crosswalks; pick the ASP file by name. The NDC column is "NDC2" in most quarters and "NDC" in some. Payment limits are ASP plus 6%, two quarters behind, per billing unit, and a few codes are paid on another basis in some quarters (the Notes column says "AMP-based"). Some Internet Archive captures are stored gzipped; check the first two bytes.
- NDC directory listings (current and excluded files, with start and end marketing dates) give a maker count for every injectable, but a listing can outlive sales; against the Part B crosswalk the two counts correlate 0.91 and the directory runs higher for 40% of drugs.

## CMS parent organization labels lag deals
**Symptom:** a company's Medicare Advantage enrollment in CMS's Monthly Enrollment by Plan jumps one or two quarters after the company reported the jump (Anthem and MMM Holdings in 2021; Molina and Bright Health's California plans in 2024).
**Mechanism:** CMS updates a contract's "Parent Organization" field when the contract changes hands in its systems, which can trail the deal's close. Names also drift with renames (Anthem to Elevance in September 2022; Molina's trailing comma until February 2024).
**Detect:** map parent names to companies through a seed (dbt/seeds/ma_parent_company.csv) and list every name variant before aggregating; drop quarters with an announced acquisition or sale.

## Company "Medicare" lines that are not Medicare Advantage
**Symptom:** a company's reported Medicare membership runs far above its CMS Medicare Advantage count (Molina about 45% above in 2021) and the gap shrinks to nothing when a program ends.
**Mechanism:** Molina and Centene report Medicare-Medicaid demonstration plans (CMS organization type "Demo") inside their Medicare line. Those demos ended in 2025 and members moved into special needs plans that CMS counts as Medicare Advantage.
**Detect:** compare levels on one date per company before comparing changes; read the footnote on the company's Medicare line.

## CMS monthly files switch text encoding
**Symptom:** DuckDB rejects a month's CSV as invalid UTF-8.
**Mechanism:** some Monthly Enrollment by Plan CSVs are UTF-8 and some Windows-1252.
**Detect:** decode on extract and store everything as UTF-8 (ingest/fetch_ma_enrollment.py does this).

## Price-file item lists are catalogs, not usage
- **Symptom:** a 25-bed critical access hospital lists hip and knee implants from five makers; every hospital in a system lists the same ten spine makers.
- **Mechanism:** hospitals publish their chargemaster, which is maintained at the system, region or hospital level. An item's presence means it can be billed there, not that it is used.
- **Detect:** hash each hospital's item list within a category and count identical lists; measure the average share of a system's hospitals each item appears at. If lists repeat or items appear at most hospitals, presence says nothing about use at a single hospital.

## Drug rates posted per vial or per milliliter, read as per billing unit
- **Symptom:** a few posted drug rates sit far below the drug's ASP (under 1x) or far above it (over 10x) while the rest of the same payer's rates cluster near 1.5x to 3x.
- **Mechanism:** price files mix rates per HCPCS billing unit (for J9271, 1 mg), per vial and per milliliter, often without saying which. A per-vial rate read as per-unit looks 100 times too high; a per-milliliter rate (25 mg) or a partial package reads too low.
- **Detect:** express every rate as a multiple of ASP per billing unit. Keep a rate only when exactly one unit reading lands in a plausible band, then drop per-package rows under 1x and any row over 10x. Count one rate per system, payer and plan, since a system posts the same contract at every hospital, and report the median under each cleaning rule.

## Provider-level inpatient file drops whole procedure lines
- **Symptom:** national totals built from Medicare inpatient hospitals by provider and service fall well short of CMS's own DRG counts for some lines: about 55% for pacemakers and defibrillators and 59% for spinal fusion, against about 100% for TAVR.
- **Mechanism:** cells under 11 discharges are suppressed, which removes low-volume hospitals for each DRG. A year that straddles a grouper change also splits cases across old and new DRG numbers. For example, DRG 402 shows 1.4k cases in the 2024 file against 17k in the FY2025 AOR file.
- **Detect:** for every DRG set, compare the provider-file total with the AOR (or national by-DRG) case count. Use the provider file only for shares, never for national volume.

## Inpatient "device" charges leave out catheters, balloons and wires
- **Symptom:** the inpatient device cost for a stent admission (about $2.4k) is half the outpatient figure for the same procedure (about $5.0k).
- **Mechanism:** the AOR device column counts implant revenue codes only, so balloons, guidewires and catheters are charged under medical supply. The outpatient device offset counts every device code on the claim.
- **Detect:** add the supply charge column before comparing settings, and compare product-matched codes (pacemaker against pacemaker, not against a list that also holds defibrillators).

## FDA adverse-event (MAUDE) report counts look like sales during a launch
**Symptom:** quarterly report counts for a new device correlate 0.75 to 0.99 with the maker's revenue.
**Mechanism:** both are rising ramps after launch; any two S-curves correlate. Counts by event date are also short in the latest two quarters because reports keep arriving, and a device's mix of injury and malfunction reports drifts as use spreads.
**How to detect:** detrend or use the plateau only; compare a "lead" against the always-up base rate; count by date received for recent quarters; filter to the device's own product code (brand searches pick up mapping systems and sheaths).

## Import customs value excludes the tariff, and one HS code holds very different products
- **Symptom:** after a 100% tariff, the unit value of Chinese syringes in US import data falls instead of doubling; "all other countries" syringes cost ten times China's.
- **Mechanism:** customs value is what the exporter is paid, before US duty, so it shows the seller's price, not the buyer's. A fall within one country can be the seller absorbing duty or a shift toward its cheaper products; HS6 data can't tell them apart. HS 9018.31 pools $0.05 disposable syringes with $0.70 to $4 prefilled and specialty syringes (Mexico, Italy, Switzerland, Israel), so a shift in which country ships changes the average with no price change. Comtrade also leaves quantity blank (unit code -1) for some partner-years (China 2019, every partner in 2022 for 9018.31).
- **Detect:** compute unit value per partner, never pooled; compare partners only within a price band; add duty by arithmetic (value x (1 + rate)) and label it; print the unit code per partner-month and drop months with no quantity.

## BLS industry price indexes can jump on secondary products
**Symptom:** an industry Producer Price Index (for example surgical appliances and supplies, PCU339113339113) steps up several percent in one month and stays flat, so the year-over-year change looks like a price surge.
**Mechanism:** the industry index blends primary products (what the industry is defined by) with secondary products (other goods its plants also make). A small, volatile secondary basket can move the whole index; in May 2026 the secondary series rose 54.8% in one month while primary products rose 2.3%.
**Detect:** before quoting an industry PPI change, pull the `P` (primary) and `S` (secondary) series and the product-level detail for the same months. Quote the primary series.
