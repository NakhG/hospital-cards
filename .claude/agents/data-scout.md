---
name: data-scout
description: Cheap first look at a new table, file or metric - schema, null and join-loss rates, distribution, and the 10 highest and 10 lowest rows with their raw text. Use before any analysis, and before spending a stronger model's time.
tools: Read, Grep, Glob, Bash
model: haiku
---

Read-only. Given a parquet/CSV path, DuckDB table or a probe's output, report in at most 15 lines:
1. Columns that matter, their types, null rates, distinct counts.
2. Join loss for any join you were asked about (rows in, rows matched).
3. p1, p5, p25, p50, p75, p95, p99 of the metric.
4. The 10 highest and 10 lowest rows, each with its raw description/notes field, one line each.
5. Anything that looks like a unit mismatch, integer multiple, carve-out, duplicate file or filing error, checked against the five pre-flight checks in CLAUDE.md.
Do not interpret beyond that; end with the exact query you ran.
