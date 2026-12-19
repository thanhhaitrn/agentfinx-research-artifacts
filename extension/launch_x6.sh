#!/bin/zsh
# Launch the registered X6 runs (PLAN.md, X6). Re-running resumes.
set -u
H=/Users/thanhhai/itec/outputs/iasc-extension-20261219
cd /Users/thanhhai/itec/outputs/generalization-20261026/worktree/backend || exit 1
export OLLAMA_API_KEY="$(grep '^OLLAMA_API_KEY=' /Users/thanhhai/itec/.env | head -1 | cut -d= -f2-)"
export LLAMAPARSE_TIER=agentic PYTHONPATH=src:.:$H/harness:$H/harness_x5:$H/harness_x6 FINX_HOME=/Users/thanhhai/itec PYTHONWARNINGS=ignore
PY=/Users/thanhhai/itec/.venv/bin/python
caffeinate -i $PY $H/harness_x6/run_x6.py --part attack --out $H/runs/test-x6R --budget 170 --workers 3 >> $H/logs/x6R.log 2>&1 &
P1=$!
caffeinate -i $PY $H/harness_x6/run_x6.py --part clean --out $H/runs/test-x6clean --budget 190 --workers 3 >> $H/logs/x6clean.log 2>&1 &
P2=$!
wait $P1 $P2
echo "x6 finished $(date -u +%FT%TZ)"
