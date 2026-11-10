#!/usr/bin/env bash
# One command from loaded data to site files.
#   HC_DATA_DIR=/path/to/hc-data ./build.sh
# Assumes ingest/fetch.py has already downloaded the sources.
set -euo pipefail
: "${HC_DATA_DIR:?Set HC_DATA_DIR to the folder holding raw/ and the Python environment}"

BIN="$HC_DATA_DIR/.venv/Scripts"
[ -d "$BIN" ] || BIN="$HC_DATA_DIR/.venv/bin"

echo "1/3 metric definitions: validate and confirm the generated model is current"
"$BIN/python" metrics/compile.py --check

echo "2/3 dbt build: models and tests"
(cd dbt && "$BIN/dbt" build --profiles-dir .)

echo "3/3 site data"
"$BIN/python" export/site_data.py

echo "Done. Preview with: $BIN/python -m http.server 8765 --directory site"
