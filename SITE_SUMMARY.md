# What the site shows

Hospital Cards is a static site built from public Medicare cost reports. It argues one point and lets the reader test it.

**The point of view.** On total supply and drug spend, hospitals in the same health system are no more alike than random groups of hospitals. So most of the money sits inside systems that already own a better-run hospital: $13.3B a year if every hospital matched its own system's best quartile. From 2026, supply inflation, tariffs and Medicaid cuts squeeze margins at once, which makes that money matter more. Closing the supply gap helps more against price shocks than against Medicaid cuts.

It is written for two readers:
- **A healthcare PE operating partner**, looking for where to start: hospitals below zero with a large gap, and systems with wide internal spread.
- **An operations or M&A lead inside a system**, looking for which line carries the gap (supplies or drugs) and which sister hospital to copy.

Figures come from each hospital's latest full-year cost report (2024 for 3,055 general acute hospitals), as filed. The squeeze is a stress test with revenue, volume and costs held fixed. It is not a forecast. Gaps are where to look, not proof of waste.

## The evidence behind the claims

1. **Owning hospitals together does little to make them spend alike.** There are 77 systems with five or more benchmarked hospitals.
   - Spread: the middle half of a system's hospitals spans a median 38 points against peers on the combined gap. Shuffling the same hospitals into random groups of the same sizes, 300 times, gives 37.5 (62% of draws are as tight).
   - The same holds among well-matched hospitals only (close peers, no transplant program, not major teaching; 52 systems): 37 against 37.5.
   - Line by line, systems show a house style: supplies 41 against 48 points, drugs 47 against 49 (40 against 47 among well-matched hospitals). A system's average levels on the two lines are uncorrelated, so the house style cancels out on total dollars.
   - About three quarters of the variance lies within systems.
2. **The gaps last for years.**
   - A hospital's rank against peers correlates 0.81 one year later and 0.58 five years later (2013 to 2023).
   - Of hospitals in the top fifth, half are still there five years on.
   - Buyers have closed large gaps: sold hospitals that started 15%+ above peers fell 17 points, against 8 for similar unsold hospitals. That rests on 31 hospitals.
3. **408 hospitals are below zero on patient care and spend 15% or more above their peers.**
   - Together that is $12.9B a year above comparable hospitals.
   - 183 of them stay below zero even after investment income, donations and other income.
4. **Closing the supply gap covers more of a price shock than of a Medicaid cut.**
   - At the default assumptions, 147 of the 1,343 hospitals above zero go below it. Closing half the gap covers 49 of them, and 31 have no gap to close.
   - Price increases alone push 65 below zero, and the gap covers 29.
   - A 10% Medicaid cut alone pushes 80 below zero, and the gap covers 26.

## The assumptions (sliders, shared across pages)

| Assumption | Default | Range | Basis |
|---|---|---|---|
| Supply cost increase | 5% | 0 to 15% | Kaufman Hall, 2026 through June, as quoted by Becker's (not yet checked on the page) |
| Drug cost increase | 6% | 0 to 20% | Same |
| Tariff add-on to supplies | 0% | 0 to 15% | Black Book survey quoted by AHA (82% expected hospital costs up 15%+); 0 by default because import share is unknown |
| Medicaid revenue reduction | 10% | 0 to 30% | Illustrative scenario for the 2025 reconciliation law; the cut per hospital is not published |
| Share of supply and drug gap closed | 50% | 0 to 100% | Reader's choice |

## Pages

### Home (`#/`)
- **Thesis:** "Health systems do not run their hospitals like one company", with a three-sentence deck. It states the 38 against 37.5 spread test (and that it holds for well-matched hospitals), the $13.3B, and the base-case result: 49 hospitals covered by closing half their gap, 31 with no supply gap to close.
- **Three named lists**, six rows each, each with a link to the full list:
  - **Below zero even after other income, with the largest supply and drug gaps** (179 hospitals; the screen list has 183 because it keeps the implausible margins). Shows margin with other income, dollars above peers, and supplies and drugs split. Total margins below -50% are left off as filing problems. Led by Virginia Mason ($120M) and Mercy Medical Center Des Moines ($85M).
  - **Likely 340B-eligible, with the largest drug gaps** (hospitals 15%+ above peers on drugs, without opposite-sign booking). The page says what a large gap can mean (infusion and oncology volume, 340B pricing share, booking) and that the cost report cannot tell these apart. Led by Massachusetts General, UCI Medical Center and University of Iowa.
  - **The most uneven systems:** eight or more benchmarked hospitals, ranked by spread, leaving off systems where one hospital carries half or more of the dollars. Each row pairs the hospital nearest the best quartile with the one furthest above peers. Led by AHS Management Company, CHRISTUS Health and Baylor Scott & White.
- **Test the 2026 to 2028 squeeze:** three scenario buttons (Base case, Tariff spike, Severe Medicaid cut), with sliders behind "Edit assumptions". Then the verdict chart, the price curve, and the hospitals the gap covers. The Severe Medicaid cut scenario sends 294 below zero, and closing half the gap covers 63.
- Transplant case study card.
- **How this is calculated:** one closed drawer with method, caveats and sources.
- The full supply benchmark, in a closed drawer.

### Hospital card (`#/<provider number>`)
For general acute hospitals, a panel at the top shows:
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
- **Inside its system**: what matching the system's best quartile is worth, and the sister hospital nearest that position.

Below the panel is the full benchmark by category, with trends, turnarounds and peers.

### Systems (`#/systems`)
- Leads with the random-grouping test.
- The table shows, for each system:
  - benchmarked hospitals (n)
  - spread across the middle half, in points and quartiles
  - dollars to best quartile, per hospital and in total
  - the hospital nearest the best quartile
  - how many hospitals go below zero under the scenario
- A column shows where each system's dollars come from: mostly one hospital (34 of 77 systems, where one hospital carries half or more) or across the system.
- Sorts by per hospital (the default), spread or total. The top by per hospital are BJC ($54.2M), Hackensack Meridian ($51.8M), UPMC ($44.4M) and Inova ($40.5M), all with the dollars mostly in one hospital.
- Each system's page has a strip chart of its hospitals against their peers and a table with verdicts.

### Screen (`#/screen`, `#/screen/<list>`)
- **Starting lists:**
  - below zero and 15%+ above peers (408)
  - the same and still below zero after other income (183)
  - supply gap covers the hit (49)
  - likely 340B-eligible and 15%+ above peers on drugs (411)
- **Filters:** state, ownership, 340B, beds, Medicaid share, supplies and drugs against peers, other income, verdict.
- **Sorts:** five orderings, such as exposure in dollars or in margin points, or gap above peers.
- **Download:** a CSV of the full filtered list, with the assumptions in its header.

### Other sections
- **Transplant programs (`#/transplant`)**: organ acquisition cost against peer programs and procurement organization effects.
- **Device makers (`#/makers`)**: recall rates against makers of similar devices.

## Method in brief

- **Peers:** the 25 hospitals nearest in beds, teaching, outpatient share, Medicaid share, setting and estimated case mix. Drug peers must also share the census region and transplant status. Peers are never matched on spending.
- **Gap:** own spend minus peer median unit cost times own volume, for supplies and drugs. The supplies and drugs dollar gaps sum to the combined gap. A hospital is left out if either line is beyond -60% or +150% of peers.
- **System best quartile:** the 25th percentile of a system's hospitals on the combined gap. Systems are grouped by home office number. Peer and system figures overlap and are never added.
- **Shock:** supplies × (price + tariff) + drugs × price + Medicaid net revenue × cut.

## Caveats on the site

- Patient services margin leaves out other income. With other income, the median 2024 margin is about +6.5%, not -0.8%.
- 340B is likely eligibility from the cost report, not HRSA participation.
- The Medicaid cut is one percentage for every state. Purchased services are not visible.
- A flagship with a cancer or transplant program spends more for reasons a cost report cannot show.

## Open

- Check the Kaufman Hall 5% and 6% figures by hand.
- Test the CSV button.
- Before naming a system in prose, inspect its members (for example, what AHS Management Company is, and ProMedica's listing of Insight Hospital).
- Decide on state-specific Medicaid cuts, a 340B participation fetch, purchased services, and publishing.
