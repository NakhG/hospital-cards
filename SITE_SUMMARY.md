# What the site shows

Hospital Supply Spending is a static site about what US hospitals spend on supplies, drugs, equipment and support services. It is built from public Medicare cost reports and related federal files. Each page asks one question a hospital operator, lender or investor would ask, and says how far public data can answer it.

Every finding passes the two reviewer briefs in `.claude/agents/` before publication; review notes are kept outside the repo.

## Readers

- **A healthcare investor, lender or operating partner**, looking for hospitals under margin pressure and where spending stands out for what a hospital treats.
- **An operations or supply chain lead inside a system**, looking for which of its hospitals to ask about first, and what the public record does and does not show.

## Pages

### Home (`#/`)
Leads with one finding and one chart: one year of the pressures takes about $22B from hospital margins and falls hardest on nonprofit and public systems (points lost by ownership), with a before-and-after margin chart for the 15 systems that buy the most supplies and drugs (`site/sections/operators.js`, live from the stress-test math). Then one row per page.


### Inputs (`#/inputs`)
- **Headline:** 160 general acute hospitals were in the costliest quarter for supply cost per adjusted discharge in both 2023 and 2024, given their Medicare service mix (MS-DRG and APC), size, teaching, specialty programs, 340B status and state, and also in the costliest quarter on all non-salary clinical cost, so booking does not decide the flag. About $2.0B above the costliest-quarter level in 2024, an upper bound; 110 hospitals and $1.7B without hospitals Medicare describes poorly. Drugs as a count only (486). No hospitals named on the page. Method fold. Source: `export/export_benchmark.py`, `probes/benchmark_probe.py`.
- Trend of median supply, drug, blood and linen spend per adjusted discharge since 2011, nominal.
- **Drugs and 340B:** contract pharmacy ownership (half with companies that also run an insurer or PBM, mostly CVS retail); the network-size link to drug spend is weak and most likely replenishment accounting.
- **Inventory:** $2.7B of inventory beyond the median 53.1 days of own supply and drug spend; financing conclusion dropped.
- **Equipment:** purchases in nominal dollars with filing errors trimmed (2024: $26.4B), lease share falling because expense grew, accumulated-depreciation age rising.
- **Hospital services:** share of hospitals with no staff of their own roughly doubled since 2012, mostly in systems; cost comparison by service and size shown with booking and allocation caveats.
- **Linen:** in-house cheaper at larger system hospitals only.

### Hospitals (`#/hospitals`)
Includes a section by health system: the same before-and-after chart for the 20 largest buyers and a table of the 25 systems with the most taken, following the assumption settings.
One year of pressure on each hospital's latest report: Medicaid cut (uniform, illustrative), supply and drug prices above revenue growth (2.3%), tariffs, and Medicare's 2027 outpatient rule. Total margin by default (switch to patient care). 148 of 2,062 hospitals above zero go below it (148 to 162 with fuller supply spend); 43 of them sit outside health systems with under 90 days of cash; the Medicaid cut alone does 85. The Medicaid cut is a national average scaled by state from KFF's allocation of CBO's estimates (dbt/seeds/medicaid_cut_by_state.csv). Seven of the 148 also have supply cost in the costliest quarter for what they treat and are listed as the first places to look. The 2027 rule section (affected 340B hospitals net about $3.6B a year; loss table ranked by share of revenue), preset lists into the screen. Browser math is parity-checked against the export.

### Hospital card (`#/<provider number>`) and brief (`#/brief/<provider number>`)
Notice for implausible filings; where it spends more than hospitals like it (position strip, gap against 25 look-alikes, the booking-proof supply flag with confidence notes, its system, inventory in days, support services per patient day); the stress-test bridge with other income and cash. The brief carries the same figures and questions only the hospital can answer. Named turnarounds and "who to call" were removed.

### Systems (`#/systems/<home office>`)
Reached from hospital cards, not the navigation: each system's hospitals against their peers and the sister hospital nearest the system's leanest quarter. A system accounts for about a fifth of the variation in booking-proof, mix-normalized cost beyond nearby hospitals in other systems, too modest a finding to lead with.

### Buyers (`#/buyers`)
Hospitals that get sold were already weaker: median margin on patient care -7.5% the year before, against -3.8% for hospitals never sold. Lasting trouble afterwards was rare (3 of 140 sales that could be followed, about the rate of comparable unsold hospitals); those three are listed with what changed. Unobserved sales and public takeovers are listed separately.

### Suppliers (`#/makers`)
Class I device recalls rose from 71 events (6%) in 2013 to 125 (13%) in 2025 while recalls fell. Maker cards show the recall record, severity, how long recalls stay open, root causes and Open Payments. Rates against peer makers were withdrawn: ten years of clearances miss older products still sold.

### Organs (`#/transplant`)
Cost per usable kidney at adult programs rose 51% from 2011 to 2024 (per transplant 71%, because more organs are passed on). Programs furthest above peers, children's hospitals left out; procurement organizations' own cost per kidney; organs passed on (21% to 26%), described as the cost report shows them, with the OIG audit framed as a counting question. Program cards show peers; children's hospitals get no gap.

### How it's built (`#/build`) and Screen (`#/screen`)
The pipeline and the private-data design; a filterable, downloadable list of every general acute hospital under the current assumptions.

## Method in brief
- **Booking-proof benchmark:** log cost per adjusted discharge regressed each year on Medicare MS-DRG and APC service mix, outpatient share, beds, teaching, Medicaid share, programs, 340B and state; residual trimmed and refit; flags need the supply lines and all non-salary clinical cost (Worksheet A column 2, lines 14, 15, 30 to 117) both in the costliest quarter two years running.
- **Peers:** the 25 nearest hospitals on structure and programs, never on spending, used for the card's look-alike comparison.
- **Raw worksheets** are joined to each hospital-year on provider and reporting period, never on the summary file's record number.
