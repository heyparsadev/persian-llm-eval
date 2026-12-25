#!/usr/bin/env bash
# Try the whole pipeline with the built-in mock model: no API key, no GPU, no cost.
# Everything goes to demo/, so the published results and leaderboard stay untouched.
set -euo pipefail

cd "$(dirname "$0")/.."
PYTHON="${PYTHON:-python3}"

for split in dev public_eval; do
  "$PYTHON" -m persian_eval.cli run --model smoke --backend mock \
    --data "data/persian_eval_v1.$split.jsonl" --output "demo/smoke.$split.json"
done
# Everyday questions are scored by judges; the mock panel stands in for them.
"$PYTHON" -m persian_eval.cli run --model smoke --backend mock \
  --data data/persian_eval_v1.kucheh.jsonl --output demo/smoke.kucheh.json
"$PYTHON" -m persian_eval.cli judge demo/smoke.kucheh.json --panel mock
"$PYTHON" -m persian_eval.cli leaderboard build demo/smoke.*.json --include-mock \
  --output demo/leaderboard.json --csv demo/leaderboard.csv
"$PYTHON" scripts/build_static_leaderboard.py --input demo/leaderboard.json --output demo/index.html
