# Working rules for this project

Public-data analysis of hospital inputs (supplies, implants, drugs, equipment, services) for readers who allocate money to them: value analysis leads, supply chain and finance leaders, distributors and GPOs, healthcare data companies, investors.

## Every finding
- **Falsify before writing.** Run the reviewer agents in `.claude/agents/` (methods-reviewer, supply-chain-practitioner) on any new finding before it reaches a page or memo.
- **Keep fact, inference and hypothesis separate** in text and in `THESIS_LOG.md`.
- **Match the basis.** Numerator and denominator must share payer (all-payer cost against Medicare fee-for-service volume is a mismatch), setting (inpatient against outpatient), period and unit.
- **Treat booking as a choice.** A cost-report line is where a hospital chose to book a cost. Confirm any gap on a measure that does not depend on that choice.
- **Fix the acceptance tests before seeing results:** coverage, one-year and three-year persistence, a mirror test, bias by size and teaching decile, and a named falsifier.
- **Name no hospital or company** until the practitioner lens has seen the top of the list.

## Pre-flight checks: how health data lies (run on every new table, metric or join)
1. **Partial bundle.** A low rate or cost (below 0.7x a benchmark) usually means a component sits elsewhere: implants carved out of a case rate, a revenue code or cost-report line not counted, a pass-through. Inspect the adjacent revenue codes, contracting fields and cost-report lines before reading it.
2. **Coarse buckets.** Billing codes (HCPCS C-codes, DRGs, revenue codes) pool unlike items. Check the spread inside a code before averaging; past about 2x, sub-segment on descriptions, units or a registry.
3. **Units and denominators.** Each against box, per day against per stay, inpatient against outpatient, payer against all-payer. Look for integer multiples among extreme ratios.
4. **Charges are not money.** Convert gross charges and percent-of-charge rates with each hospital's own cost-to-charge ratio, or to paid dollars, before comparing hospitals.
5. **Entities and time drift.** Mergers, CCN, NPI and TIN changes, snapshot flags and reporting lags. Print join loss and align periods before claiming a trend.

## Anomaly first
Before stating a finding from a new metric, print its distribution (p1, p5, p25, p50, p75, p95, p99), null and join-loss rates, and look at the 10 highest and 10 lowest rows with their raw descriptions and notes. Explain them. When they reveal a new distortion, add it to DATA_QUIRKS.md as a general pattern (symptom, mechanism, how to detect it) before going on.

## After every data run, say
1. What could be wrong with this number: a join, a unit, a definition, a booking choice or a filing error.
2. Where the clinical, operations/finance and investor views disagree about it.
3. The three to five next questions that would change the conclusion, and what result would falsify it.

## State files
- `DATA_QUIRKS.md` (public): traps already found. Add to it whenever a new one turns up.
- `DECISIONS.md` (private, in `.git/info/exclude`): what was excluded or withdrawn, and why. The site is a showcase, not a working doc: never surface withdrawn findings or process logs on it or in the public repo.
- `THESIS_LOG.md` (private, in `.git/info/exclude`): active hypotheses, confidence, falsifiers.
- `FIX_LIST.md` (private): the December 2026 review and its fixes.

## Mechanics
- Python: `$HC_DATA_DIR/.venv`; set `HC_DATA_DIR` and `PYTHONIOENCODING=utf-8`. The build is `bash build.sh`. Exports run alphabetically, so `export_benchmark.py` runs before `export_squeeze.py`.
- Join raw worksheets (`stg_hcris_nmrc`) to a hospital-year on provider and reporting period through `stg_hcris_rpt`, never on `fct_hospital_year.rpt_rec_num`.
- Publishing (`scripts/publish_pages.sh`) and pushes need an explicit go-ahead.
- Writing: no em dashes, no "not X, it's Y", define terms before use, and never use "scam", "fraud" or "bleeding".
