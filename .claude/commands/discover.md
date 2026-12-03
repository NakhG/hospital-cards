---
description: Hypothesis tournament on the warehouse - generate, try to kill, rank, log
---
Run one discovery cycle on: $ARGUMENTS

1. **Generate (parallel, isolated):** spawn three subagents with no shared context: a value analysis director, a health-system supply chain CFO, and a healthcare long/short analyst. Each reads CLAUDE.md, DATA_QUIRKS.md and DECISIONS.md, inspects the DuckDB schema (read only), and proposes 3 concrete, testable hypotheses: claim, the query that tests it, the result that would kill it, and who makes or loses money if it holds. Skip anything already in DECISIONS.md.
2. **Kill (one verifier):** a separate subagent following .claude/agents/methods-reviewer.md tries to break each hypothesis with real queries: unit, payer and setting mismatches, booking choice, single-hospital outliers, small cells, and a permutation or placebo test (shuffle hospitals or years; the signal must vanish). Survivors carry their numbers; the dead go to DECISIONS.md with the reason they died.
3. **Rank:** compare survivors pairwise (not on a 1-10 scale) on non-obviousness to a hospital CFO, dollars at stake, and whether a distributor, GPO, data company or investor could act on it. Keep the top two.
4. **Log:** record the top two in THESIS_LOG.md with confidence and falsifiers, and report them in under 200 words. Publish nothing; findings reach the site only after the full review in CLAUDE.md.
