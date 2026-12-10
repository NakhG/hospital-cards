#!/usr/bin/env bash
# One command from loaded data to site files.
#   HC_DATA_DIR=/path/to/hc-data ./build.sh
# Assumes the ingest scripts have already downloaded the sources.
#
# HC_WAREHOUSE overrides the DuckDB file (default $HC_DATA_DIR/warehouse.duckdb),
# so two sessions can build in parallel without locking each other out.
set -euo pipefail
: "${HC_DATA_DIR:?Set HC_DATA_DIR to the folder holding raw/ and the Python environment}"

BIN="$HC_DATA_DIR/.venv/Scripts"
[ -d "$BIN" ] || BIN="$HC_DATA_DIR/.venv/bin"

echo "1/4 metric definitions: validate and confirm the generated models are current"
"$BIN/python" metrics/compile.py --check

echo "2/4 dbt build: models and tests"
(cd dbt && "$BIN/dbt" build --profiles-dir .)

echo "3/4 site data: one export script per domain"
for f in export/export_*.py; do
  [ "$f" = export/export_architecture.py ] && continue
  echo "  $f"
  "$BIN/python" "$f"
done

echo "4/4 the build page: describes the build above from its own records, so it runs last"
"$BIN/python" export/export_architecture.py

echo "Done. Preview with: $BIN/python -m http.server 8765 --directory site"
