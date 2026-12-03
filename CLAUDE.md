# Working rules for this project

Public-data analysis of hospital inputs (supplies, implants, drugs, equipment, services) for readers who allocate money to them: value analysis leads, supply chain and finance leaders, distributors and GPOs, healthcare data companies, investors.

## Every finding
- **Falsify before writing.** Run the reviewer agents in `.claude/agents/` (methods-reviewer, supply-chain-practitioner) on any new finding before it reaches a page or memo.
- **Keep fact, inference and hypothesis separate** in text and in `THESIS_LOG.md`.
- **Match the basis.** Numerator and denominator must share payer (all-payer cost against Medicare fee-for-service volume is a mismatch), setting (inpatient against outpatient), period and unit.
- **Treat booking as a choice.** A cost-report line is where a hospital chose to book a cost. Confirm any gap on a measure that does not depend on that choice.
- **Fix the acceptance tests before seeing results:** coverage, one-year and three-year persistence, a mirror test, bias by size and teaching decile, and a named falsifier.
- **Name no hospital or company** until the practitioner lens has seen the top of the list.

## After every data run, say
1. What could be wrong with this number: a join, a unit, a definition, a booking choice or a filing error.
2. Where the clinical, operations/finance and investor views disagree about it.
3. The three to five next questions that would change the conclusion, and what result would falsify it.

## State files
- `DATA_QUIRKS.md` (public): traps already found. Add to it whenever a new one turns up.
- `DECISIONS.md` (public): what was excluded or withdrawn, and why.
- `THESIS_LOG.md` (private, in `.git/info/exclude`): active hypotheses, confidence, falsifiers.
- `FIX_LIST.md` (private): the December 2026 review and its fixes.

## Mechanics
- Python: `$HC_DATA_DIR/.venv`; set `HC_DATA_DIR` and `PYTHONIOENCODING=utf-8`. The build is `bash build.sh`. Exports run alphabetically, so `export_benchmark.py` runs before `export_squeeze.py`.
- Join raw worksheets (`stg_hcris_nmrc`) to a hospital-year on provider and reporting period through `stg_hcris_rpt`, never on `fct_hospital_year.rpt_rec_num`.
- Publishing (`scripts/publish_pages.sh`) and pushes need an explicit go-ahead.
- Writing: no em dashes, no "not X, it's Y", define terms before use, and never use "scam", "fraud" or "bleeding".
