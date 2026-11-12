# What the site shows

Hospital Cards is a static site built from public Medicare data. It helps a reader decide which US general acute hospitals are most exposed to the 2026 to 2028 margin squeeze, and how much of the hit each could offset by bringing its supply and drug spending in line with comparable hospitals, including its own sister hospitals.

It is written for two readers:
- **A healthcare private equity operating partner**, looking for exposed hospitals with a gap that can be fixed.
- **An operations or M&A lead inside a system**, looking for an offset plan and a sister hospital to copy.

Figures are as of each hospital's latest full-year Medicare cost report (2024 for 3,055 general acute hospitals). The scenario is a stress test with revenue, volume and costs held as filed. It is not a forecast.

## The argument in four numbers (default assumptions)

- The shocks take **$24.5B a year** out of patient services margins, a median of **1.65 margin points** per hospital.
- Of **1,343** hospitals that make money on patient care, **147** would go negative.
- Closing half of their supply and drug gap against comparable hospitals covers the hit for **43** of them. For 56 it is not enough, and 48 cannot be benchmarked.
- Inside **77** health systems, bringing each hospital to its own system's best quartile is worth **$12.3B a year**.

Moving the sliders to the severe case (tariffs at 15%, Medicaid cut at 30%) sends 365 hospitals negative. A gap close then covers only 58. Supply discipline offsets price inflation well, but it cannot offset a large Medicaid cut.

## The assumptions (reader-set sliders)

| Assumption | Default | Range | Basis |
|---|---|---|---|
| Supply cost increase | 5% | 0 to 15% | Kaufman Hall, 2026 year to date through June, as quoted by Becker's (not yet checked on the page) |
| Drug cost increase | 6% | 0 to 20% | Same |
| Tariff add-on to supplies | 0% | 0 to 15% | Black Book survey quoted by AHA: 82% expected tariffs to raise hospital costs 15% or more. The default is 0 because import share per hospital is unknown |
| Medicaid revenue reduction | 10% | 0 to 30% | Illustrative scenario for the 2025 reconciliation law (provider-tax limits, state-directed payments stepped down from 2028). The cut per hospital is not published |
| Share of supply and drug gap closed | 50% | 0 to 100% | Reader's choice. Gaps are where to look, not proof of waste |

The sliders are shared by every page and remembered in the browser. Each one shows its source.

## Pages

### Home (`#/`)
- A headline and supporting line that recompute as the sliders move.
- A bar chart of where every hospital lands: absorbs it, gap close covers it, gap too small, gap not measured, below zero on patient care already, or not enough data.
- A line chart of how many hospitals turn negative as supply and drug prices rise from 0 to 20%, with and without closing the chosen share of the gap.
- The hospitals a gap close would keep above water, largest gaps first.
- Four findings from the benchmark:
  - **Gaps last.** A hospital's rank against its peers correlates 0.80 with its rank a year later and 0.57 five years later.
  - **The largest prize is inside systems.** In a typical system, the hospital at the 75th percentile sits 37 points further above its peers than the one at the 25th.
  - **A new owner does not close the gap on its own.** Hospitals that were sold improved only slightly more than similar hospitals that were not.
  - **How to read this.** Notes on what the figures can and cannot show.
- Underneath, the supply benchmark in its own right: spend trends since 2011, gaps by category, turnaround examples, and equipment reinvestment.

### Hospital card (`#/<provider number>`)
For general acute hospitals, a squeeze panel at the top:
- A **verdict**: absorbs it / gap close covers it / gap too small to cover it / gap not measured / below zero on patient care already.
- **Exposure** in dollars and margin points, split into supplies, drugs and Medicaid.
- **Patient services margin** before and after the shock.
- **Gap against peers**: dollars and percent above the 25 most comparable hospitals, and what closing the chosen share is worth.
- **Inside its system**: what matching the system's best quartile is worth, and the sister hospital nearest that position, named and linked.
- Compact sliders.

Below the panel is the full supply benchmark: spend by category (supplies and implants, drugs, linen, blood, equipment) against peers, trend against peers, comparable hospitals that closed a similar gap, the peer list and context measures.

### Systems (`#/systems`, `#/systems/<home office number>`)
- **All systems**: the 77 systems with five or more benchmarked hospitals, ranked by the dollars to reach their own best quartile. Each row shows the spread from best to worst quartile, the internal benchmark hospital, and how many hospitals turn negative under the scenario. At the top are HCA ($1.49B), AdventHealth, BJC, Trinity and Tenet.
- **One system**: a strip chart of every member hospital against its peers, with the best-quartile line marked, and a table with each hospital's gap, the dollars to the best quartile, its margin before and after, and its verdict.

### Screen (`#/screen`)
- Every current general acute hospital in one table.
- **Filters**: state, in a system or standalone, likely 340B-eligible, beds, Medicaid share of revenue, verdict.
- **Sorts**: exposure in dollars, exposure in margin points, gap above peers, gap to system best quartile, lowest margin after.
- A CSV download of the filtered list, with the assumptions written in its header.

### Other sections
- **Transplant programs (`#/transplant`)**: organ acquisition cost per transplant against peer programs. Kidney cost rose from about $80K to $137K per transplant. Shows the effect of each organ procurement organization.
- **Device makers (`#/makers`)**: recall rates per manufacturer against makers of similar devices.

## How the numbers are made

- **Peers**: the 25 hospitals nearest in beds, teaching intensity, outpatient share, Medicaid share, rural or urban setting, and estimated case mix. Peers are never matched on spending.
- **Gap**: own supplies-plus-drugs spend minus the peer median unit cost times own volume. It is left out when either category is beyond -60% or +150% of the peer median, which usually means the cost is booked elsewhere.
- **Within-system gap**: each hospital's gap compared with the 25th percentile of its own system's hospitals. Systems are grouped by home office number. Peer and system gaps overlap and are never added together.
- **Shock**: supplies × (price + tariff) + drugs × price + Medicaid net revenue × cut.

## Caveats shown on the site

- Patient services margin leaves out other income (investments, donations, grants, cafeteria and parking). That is why about half of hospitals are below zero on it. Including other income, the median 2024 margin is about +6.5% rather than -0.8%.
- 340B status is **likely eligibility** from the cost report (nonprofit or government, DSH percentage above 11.75%). It is not HRSA participation, because HRSA's list cannot be downloaded.
- The Medicaid cut is applied uniformly to every state. Purchased services are not visible in the data.
- Medicaid revenue is missing for 193 hospitals, and the supply and drug gap cannot be measured for 1,077.
- A gap is a place to look, not proof of waste. A cancer or transplant program spends more for reasons a cost report cannot show.

## Not yet done

- Check the Kaufman Hall 5% and 6% figures by hand.
- Test the CSV download button.
- Decide on state-specific Medicaid cuts, a 340B participation fetch, and purchased services.
- Publishing (not done; needs your go-ahead).
