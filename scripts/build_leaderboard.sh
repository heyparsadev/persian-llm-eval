#!/usr/bin/env bash
set -euo pipefail

cd "$(dirname "$0")/.."
PYTHON="${PYTHON:-python3}"

# Glob only top-level results/, skipping results/legacy/.
shopt -s nullglob
RESULTS=(results/*.json)
shopt -u nullglob

"$PYTHON" -m persian_eval.cli leaderboard build "${RESULTS[@]}" --output leaderboard/leaderboard.json --csv leaderboard/leaderboard.csv
"$PYTHON" scripts/build_static_leaderboard.py
"$PYTHON" -m persian_eval.cli leaderboard build "${RESULTS[@]}" --output spaces/leaderboard/leaderboard.json --csv spaces/leaderboard/leaderboard.csv
"$PYTHON" scripts/build_tables.py
