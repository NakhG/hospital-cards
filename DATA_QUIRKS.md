# Data quirks

Traps found in the public data. Each was found the hard way; check here before trusting a surprising number.

## Medicare cost reports (HCRIS 2552-10)

**Joins and record numbers**
- **Two snapshots, two record numbers.** The CMS cost report summary file and the raw HCRIS files are separate snapshots, and for recent reports their record numbers differ. Join raw worksheet cells to a hospital-year on provider and reporting period (`stg_hcris_rpt`). Joining on the summary record number silently dropped about 40% of 2024 reports.

**Where costs are booked**
- **Supplies.** Worksheet A lines 14, 71 and 72 hold only the supplies a hospital chooses to book there; many leave supplies in the operating room, cath lab or other departments. These lines hold a median 52% of non-salary clinical cost (column 2, lines 14, 15 and 30 to 117), with a 10th to 90th percentile range of 32% to 71%. Any gap on these lines needs confirming on a measure that does not depend on booking.
- **Maintenance.** Many hospitals report maintenance (line 6) together with plant operations (line 7). Compare the two combined.
- **Allocated cost.** Allocation can reverse a comparison. Contracted dietary looks cheaper than in-house only after overhead allocation (Worksheet B); on direct cost it is 4% to 5% dearer.
- **Per patient day for space-driven services.** Housekeeping cost follows floor space and hours served, not patient days. When volume falls, cost per adjusted patient day rises with no change in the service. Use the line's own Worksheet B-1 allocation statistic (or total dollars) as the denominator, and check that the statistic itself is steady over the window.
- **The allocation statistic can change with the vendor.** The dietary statistic on Worksheet B-1 (meals served, or patient days) fell about 6% at hospitals that contracted dietary out, against peers, because contractors count meals differently. Before using a B-1 statistic as a denominator around a change, test whether the change moved the statistic.
- **Outsourcing rarely comes alone.** Hospitals that contracted out housekeeping also cut total payroll about 9% against peers, and about a third contracted out dietary in the same year. A switch in one line is often a wider restructuring; report single-line and combined switches apart.

**Margins and balance sheets**
- **Hospitals with home offices.** For system hospitals, cash and payables can sit with the parent: days of cash read near zero, and leaving a chain moves payables onto the hospital's own books. Compute days of cash only for hospitals without a home office.
- **Hospital books are not company accounts.** Cost-report margins leave out interest, taxes and unallocated corporate cost, so investor-owned chains show hospital margins well above their reported company margins. Compare changes, not levels.
- **Public hospitals.** County and state hospitals often book tax support and public funding outside patient revenue. 118 general acute hospitals show patient-care margins below −50%; flag them and do not rank them.

**Filing errors and filing changes**
- **Equipment purchases.** Some reports carry filing errors, such as $2.99B of purchases on a $0.41B opening balance. Trim purchases above three times the opening balance, or above $50M with no opening balance.
- **Outpatient share.** Jumps of more than 15 points from one year to the next are usually filing changes (for example 0.04 to 0.59). Exclude those hospital-years from gaps and turnarounds.
- **Implants (Worksheet D).** Medicare's own cost of implants charged to patients is on Worksheet D-3 (inpatient, line 72 column 3) and Worksheet D Part V (outpatient, line 72 column 5). It is cost derived from charges times the line's cost-to-charge ratio.

## Medicare discharges and services
- Procedure-family volumes are highly collinear across hospitals (large hospitals do everything). Fitting per-family cost weights from hospital totals identifies size, not per-procedure intensity: implied weights come out at $0 or 5x plausible. Take weights from outside the fit.
- **Fee-for-service only.** MS-DRG (inpatient) and APC (outpatient) volumes are traditional Medicare. Kaiser hospitals and some public hospitals see few such patients (fee-for-service discharges under 2.5% of adjusted discharges), so Medicare-based case mix describes them poorly.
- **Small cells suppressed.** CMS suppresses DRG cells under 11 discharges, so small hospitals are partly or wholly missing.
- **Snapshot flags.** 340B registration and Provider of Services program flags are current snapshots; applying them to past years is an approximation.

- CMS's IPPS AOR file gives device charges per MS-DRG, but by grouper version: weight each claims year with a matching version (V41 fits 2020-2023 far better than V42, which renumbered stents to 321/322 and defibrillators to 275-277). Never let an unmatched DRG default to zero.
- Suppressed DRG cells (<11) understate small hospitals' volume and are device-heavy; scale by S-3 line 14 column 13 Medicare discharges over DRG-file discharges, and expect a residual size gradient.
- A line-72 implant cost-to-charge ratio above 0.8 (Aspirus Wausau 2.06 in 2023) is a filing problem.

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
