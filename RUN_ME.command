#!/usr/bin/env bash
set -euo pipefail

cd "$(dirname "$0")"

echo "== Persian LLM Eval: local demo =="

# The package needs Python 3.10 or newer, but the python3 that macOS ships is 3.9,
# so look for a newer one before giving up.
is_supported() {
  "$1" -c 'import sys; sys.exit(sys.version_info < (3, 10))' >/dev/null 2>&1
}

find_python() {
  local candidate found
  for candidate in .venv/bin/python python3.14 python3.13 python3.12 python3.11 python3.10 \
    python3 /opt/homebrew/bin/python3 /usr/local/bin/python3; do
    if is_supported "$candidate"; then
      command -v "$candidate"
      return
    fi
  done
  for candidate in uv "$HOME/.local/bin/uv" /opt/homebrew/bin/uv; do
    if found="$("$candidate" python find '>=3.10' 2>/dev/null)" && is_supported "$found"; then
      echo "$found"
      return
    fi
  done
  return 1
}

if ! PYTHON="$(find_python)"; then
  echo
  echo "این پروژه به پایتون ۳٫۱۰ یا بالاتر نیاز دارد و روی این مک پیدا نشد."
  echo "از نشانی زیر نصبش کن و دوباره روی همین فایل دابل‌کلیک کن:"
  echo "Python 3.10 or newer is needed. Install it from the page below, then run this again:"
  echo "  https://www.python.org/downloads/"
  exit 1
fi
export PYTHON
echo "Using $("$PYTHON" --version) ($PYTHON)"

"$PYTHON" -m unittest discover -b -s tests
"$PYTHON" -m persian_eval.cli validate --dataset data/persian_eval_v1.*.jsonl
"$PYTHON" -m persian_eval.cli leakage data/persian_eval_v1.*.jsonl
bash scripts/run_demo.sh

echo
echo "Done. The demo leaderboard is in demo/index.html (made-up answers, not real results)."
echo "The published leaderboard is in leaderboard/index.html."
if [ -t 1 ] && command -v open >/dev/null 2>&1; then
  open demo/index.html
fi
echo
echo "You can close this window."
