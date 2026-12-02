# What the site shows

Hospital Supply Spending is a static site about what US hospitals spend on medical inputs and equipment (supplies and implants, drugs, linen, blood and organs, capital equipment), built from public Medicare cost reports. It argues one point and lets the reader test it.

**The point of view.** On total supply and drug spend, hospitals in the same health system are no more alike than random groups of hospitals. So most of the money sits inside systems that already own a better-run hospital: $13.1B a year if every hospital matched its own system's leanest quarter. From 2026, supply inflation, tariffs and Medicaid cuts squeeze margins at once, which makes that money matter more. Closing the supply gap helps more against price shocks than against Medicaid cuts.

It is written for two readers:
- **A healthcare PE operating partner**, looking for where to start: hospitals below zero with a large gap, and systems with wide internal spread.
- **An operations or M&A lead inside a system**, looking for which line carries the gap (supplies or drugs) and which sister hospital to copy.

Figures come from each hospital's latest full-year cost report (2024 for 3,055 general acute hospitals), as filed. The squeeze is a stress test with revenue, volume and costs held fixed. It is not a forecast. Gaps are where to look, not proof of waste.

## The evidence behind the claims

1. **Owning hospitals together does little to make them spend alike.** There are 77 systems with five or more benchmarked hospitals.
   - Spread: the middle half of a system's hospitals spans a median 38 points against peers on the combined gap. Shuffling the same hospitals into random groups of the same sizes, 300 times, gives 38 (58% of draws are as tight).
   - The same holds among well-matched hospitals only (close peers, no transplant program, not major teaching; 50 systems): 36 against 37.
   - Line by line, systems show a house style: supplies 40 against 48 points, drugs 46 against 48 (39 against 44 among well-matched hospitals). A system's average levels on the two lines are uncorrelated, so the house style cancels out on total dollars.
   - About three quarters of the variance lies within systems.
2. **The gaps last for years.**
   - A hospital's rank against peers correlates 0.82 one year later and 0.57 five years later (2013 to 2023).
   - Of hospitals in the top fifth, half are still there five years on.
   - Buyers have closed large gaps: sold hospitals that started 15%+ above peers fell 17 points, against 9 for similar unsold hospitals. That rests on 32 hospitals.
3. **413 hospitals are below zero on patient care and spend 15% or more above their peers.**
   - Together that is $12.2B a year above comparable hospitals.
   - 178 of them stay below zero even after investment income, donations and other income.
4. **Closing the supply gap covers more of a price shock than of a Medicaid cut.**
   - At the default assumptions (including Medicare's 2027 outpatient rule), 138 of the 1,343 hospitals above zero go below it. Closing half the gap covers 45 of them, and 29 have no gap to close.
   - Price increases alone push 65 below zero, and the gap covers 32.
   - A 10% Medicaid cut alone pushes 80 below zero, and the gap covers 24.

## The assumptions (sliders, shared across pages)

| Assumption | Default | Range | Basis |
|---|---|---|---|
| Supply cost increase | 5% | 0 to 15% | Kaufman Hall, 2026 through June, as quoted by Becker's (not yet checked on the page) |
| Drug cost increase | 6% | 0 to 20% | Same |
| Tariff add-on to supplies | 0% | 0 to 15% | Black Book survey quoted by AHA (82% expected hospital costs up 15%+); 0 by default because import share is unknown |
| Medicaid revenue reduction | 10% | 0 to 30% | Illustrative scenario for the 2025 reconciliation law; the cut per hospital is not published |
| Share of supply and drug gap closed | 50% | 0 to 100% | Reader's choice |

## Pages

Each page answers one question and owns its evidence; the home page routes to them. Header links: Inputs, Hospitals, Systems, Buyers, Suppliers, How it's built. The screen and transplant pages have no header link and are reached from Hospitals and Inputs.

### Charts and "Use this to" lines (2026-11-30)
Every page opens with a "Use this to ..." line naming the decision it serves, and carries the finding in a chart before any table:
- **Home:** the systems finding leads, with the three largest systems beside random groups of the same size; each follow-up row carries a small chart (input bars, the price curve, sold against never sold, organs passed on, class I recall share).
- **Systems:** the six largest multi-hospital systems, each as a row of dots beside a random group of the same size drawn from the tested pool, middle half shaded and its width printed (first view: per system, the median-width of 101 draws; "Draw new random groups" shows single draws). The 36 against 38 test (tighter than 96% of 300 reshuffles) is stated in text, with the small-group caveat in the fold. Then a strip per system for the 20 with most dollars at stake, leanest quarter marked. Test details moved into a fold.
- **Buyers:** warning-sign rate, sold against never sold, by whether the hospital was already losing money; margin before and after for each flagged sale.
- **Hospital card:** a margin bridge (as filed, each pressure, after, closing the gap) that follows the sliders, and a strip placing the hospital and its sister hospitals among all hospitals on supplies and drugs.
- **Hospitals:** each hospital's gain or loss under the 2027 outpatient rule, 340B against the rest.
- **Inputs:** dollars above peers by input, and days on hand against spend gap with a median line.
- **How it's built:** the pipeline and the private-data design drawn as flows.
Chart colors: site blue and orange, checked for colorblind separation in light and dark (dark orange #e8621c); green and red are never the only signal. Label columns shrink on phones.

### Home (`#/`)
- Leads with one finding: supply and drug spending varies almost as much within a health system as between unrelated hospitals. The three largest systems sit beside random groups of the same size, then the $12.9B a year that matching each system's leaner quarter is worth, linked to Systems.
- "The questions that follow": one row per page, each opening with the question it answers (where is the money, which hospitals cannot absorb 2026 to 2028, what happens after a sale, what transplant programs pay for organs, how device makers' recall records compare, can the numbers be trusted), its headline number and a small chart.

### Inputs (`#/inputs`)
What each input costs against comparable hospitals, category by category:
- **Supplies, drugs, blood and linen:** the 2011-onward trend of median spend per adjusted discharge, then per category how many hospitals are 15%+ above peers, the dollars above, how many closed the gap within three years, and recent turnarounds.
- **Drugs and 340B:** the share of contract pharmacy arrangements with insurer- or PBM-owned pharmacies, the larger-network finding (computed on the page; +8% against -5% in the 2024 data), and a link to the 340B screen list.
- **Inventory and cash:** days on hand by quarter of spend against peers (68.7 against 47), then cash held in stock, in days of each hospital's own spend. The median is 53.1 days; the 1,904 benchmarked hospitals hold $2.7B beyond it out of $18.3B of stock, 28% of it at the largest ten, mostly system flagships. The 121 independent hospitals (no home office, no AHRQ system) hold $73M beyond it; among them the most-stocked quarter pays bills in 18 days, the least-stocked in 31 (about 31 hospitals each). Top ten table with each hospital's system. Reports over 365 days are left off (10).
- **Equipment:** record purchases, lease share falling, equipment still ageing.
- **Hospital services:** in-house against contracted for maintenance, plant operations and utilities, linen, housekeeping and dietary, as the percentage gap between contracted and in-house cost per service and bed band (dot chart), and the share contracted in 2012 against 2024. Hospital cards add a "Hospital services" line: dollars above the median for hospitals the same size, by service.
- **Linen:** in-house laundries against outsourced, by size, and the metro test.
- **Organs:** a pointer to `#/transplant`.

### Hospitals (`#/hospitals`)
- **The 2026 to 2028 stress test,** moved from the home page: scenario buttons (Base case, Tariff spike, Severe Medicaid cut), sliders behind "Edit assumptions", the verdict chart, the price curve, and the hospitals the gap covers. Runs the browser-against-export parity check (`window.__squeezeParity`).
- **Medicare's 2027 outpatient rule:** what the final rule does and CMS's own per-hospital estimate beyond the 2.3% update ($3.3B a year from 340B hospitals; 651 of 1,035 affected behind; others gain $1.2B), the ten largest losses (Stanford $69M, Mass General $66M, NYU Langone $64M), and a "Without the 2027 outpatient rule" scenario button. On by default. Hospital cards show each hospital's effect, and the exposure split includes it.
- **Lists to start from:** links into the screen's preset lists.
- **How this is calculated:** method, specialty-program matching, caveats and sources.

### Hospital card (`#/<provider number>`)
Where a hospital's margin on patient care is below −50% (118 of 3,055 in the stress test), a note above everything says the filing likely books funding outside patient revenue and to read the card with care; the brief carries the same note. For general acute hospitals, the first panel is where it spends more than hospitals like it (position strip, gap to its 25 look-alikes split into supplies and drugs, its system, stock on hand, support services; never added together). The stress-test panel follows and shows:
- **Verdict** under the current assumptions. Possible verdicts:
  - absorbs the hit
  - supply gap covers the hit
  - supply gap too small to cover it
  - goes below zero, already at or below peers
  - goes below zero, spend not benchmarked
  - below zero on patient care and 15%+ above peers
  - below zero on patient care already
  - not enough data
- **Exposure** in dollars and margin points, split into supplies, drugs and Medicaid.
- **Margin** before and after the shock.
- **Where the gap is**: supplies and drugs separately, in percent and dollars, beside the sister hospital's position on each. A notice appears when the two lines point opposite ways by 15% or more, which usually means cost booked on the other line. A note appears for hospitals with transplant programs.
- **Inside its system**: what matching the system's leanest quarter is worth, and the sister hospital nearest that position.
- **Supplies and drugs on hand**: days on hand, days of its own spend against the 53.1 median, the dollars it would release at the median (with a caveat for system hospitals), and days to pay bills for independent hospitals only.

Below the panel is the full benchmark by category, with trends, turnarounds and peers.

### Systems (`#/systems`)
- Leads with the random-grouping test, repeated with AHRQ's independent system definitions (36 against 39), and AHRQ ownership: investor-owned systems sit -3% against peers, Catholic -1%, secular nonprofit +10%, public +16%, with sister hospitals spread almost as widely as random inside every type. An owner column shows each system's AHRQ ownership.
- The table shows, for each system:
  - benchmarked hospitals (n)
  - spread across the middle half, in points and quartiles
  - dollars to leanest quarter, per hospital and in total
  - the hospital nearest the leanest quarter
  - how many hospitals go below zero under the scenario
- A column shows where each system's dollars come from: mostly one hospital (39 of 77 systems, where one hospital carries half or more) or across the system.
- Sorts by per hospital (the default), spread or total. The top by per hospital are The Methodist Hospital system ($52.9M), BJC ($49.0M), Baptist Health South Florida ($44.7M) and MUSC ($44.2M).
- Each system's page has a strip chart of its hospitals against their peers and a table with verdicts.

### Screen (`#/screen`, `#/screen/<list>`)
- **Starting lists:**
  - below zero and 15%+ above peers (413)
  - the same and still below zero after other income (178)
  - supply gap covers the hit (49)
  - in 340B and 15%+ above 340B peers on drugs (426)
- **Filters:** state, ownership, 340B, beds, Medicaid share, supplies and drugs against peers, other income, verdict.
- **Sorts:** five orderings, such as exposure in dollars or in margin points, or gap above peers.
- **Download:** a CSV of the full filtered list, with the assumptions in its header.

### Buyers (`#/buyers`)
- Sold hospitals show financial warning signs after the sale about four times as often as hospitals that stay with their owner (6.3% of 176 sales against 1.5%; 6.7% against 1.4% among hospitals already losing money).
- A table of the 11 sales followed by two or more signs, each with revenue, margin, unpaid-bill days and cash before and after, the buyer's legal name, and published reporting where it was read (American Healthcare Systems). All 176 sales in a closed section.

### Suppliers (`#/makers`)
- Device makers' FDA recall records against makers of similar devices, grouped under current parent companies. Planned: drug maker reliability and shortages, GPO and pharmacy chain ownership.

### How it's built (`#/build`)
- The eight-stage pipeline from sources to site, each linked to its folder, with counts (70 files, 40 models, 82 tests, 16 probes); the rules that keep numbers honest; and a design, marked not built, for the same architecture on a health system's own data: item-level data, a governed metric layer, nightly peer-band monitoring, read-only root cause agents, deterministic re-checks of every agent claim, and less deterministic work such as negotiation prep, regulatory watch and acquisition diligence.

### One-page brief (`#/brief/<provider number>`)
- A printable page per general acute hospital, linked from its card and from each screen row: "Where to look" (peer gap with supplies and drugs split, gap to its system's leanest quarter, stock above the median, support services above hospitals its size at its wages, never added together), the 2026 to 2028 pressures at the sourced defaults with the margin before and after, 340B status, questions the cost report cannot answer chosen from its own figures, and who to call (its system's benchmark hospital and comparable hospitals that closed a gap on the same line). Print styles hide the header and footer.

### Transplant programs (`#/transplant`)
- Organ acquisition cost against peer programs and procurement organization effects. Reached from Inputs and the home page.

## Method in brief

- **Peers:** the 25 hospitals nearest in beds, teaching, outpatient share, Medicaid share, setting and estimated case mix, plus specialty programs (open heart, burn, trauma, transplant and implant volume for supplies; chemotherapy, burn, cancer discharges and radiation therapy for drugs). After that matching, programs explain about 1% of what remains; burn units on drugs and outpatient infusion volume are the residuals. Drug peers must also share the census region, transplant status and 340B status that year (HRSA registration spells). Peers are never matched on spending.
- **Gap:** own spend minus peer median unit cost times own volume, for supplies and drugs. The supplies and drugs dollar gaps sum to the combined gap. A hospital is left out if either line is beyond -60% or +150% of peers.
- **System leanest quarter:** the 25th percentile of a system's hospitals on the combined gap. Systems are grouped by home office number. Peer and system figures overlap and are never added.
- **Shock:** supplies × (price + tariff) + drugs × price + Medicaid net revenue × cut.

## Caveats on the site

- Patient services margin leaves out other income. With other income, the median 2024 margin is about +6.5%, not -0.8%.
- 340B participation and contract pharmacies come from HRSA's daily export, as of the export date (1,346 current general acute hospitals participate).
- The Medicaid cut is one percentage for every state. Purchased services are not visible.
- Burn units still run about 23% above peers on drugs, and outpatient infusion volume is not published per hospital.

## Open

- Check the Kaufman Hall 5% and 6% figures by hand.
- Confirm AHRQ ownership codes against its technical documentation.
- Before naming a system in prose, inspect its members (for example, ProMedica's listing of Insight Hospital).
- Decide on state-specific Medicaid cuts, purchased services, and publishing.
