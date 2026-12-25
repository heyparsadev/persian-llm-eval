#!/usr/bin/env bash
set -euo pipefail

cd "$(dirname "$0")/.."
PYTHON="${PYTHON:-python3}"

"$PYTHON" -m unittest discover -b -s tests
"$PYTHON" -m persian_eval.cli validate --dataset data/persian_eval_v1.*.jsonl
"$PYTHON" -m persian_eval.cli leakage data/persian_eval_v1.*.jsonl
"$PYTHON" scripts/validate_dataset.py --strict-min-count data/persian_eval_v1.*.jsonl
"$PYTHON" scripts/build_practical_items.py --check
"$PYTHON" scripts/build_challenge_items.py --check
"$PYTHON" scripts/build_kucheh_items.py --check
"$PYTHON" scripts/build_tables.py --check
"$PYTHON" -m py_compile spaces/leaderboard/app.py
