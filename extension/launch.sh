#!/bin/zsh
# Launch the registered IASC-extension runs (PLAN.md). Re-running resumes.
set -u
H=/Users/thanhhai/itec/outputs/iasc-extension-20261219
cd /Users/thanhhai/itec/outputs/generalization-20261026/worktree/backend || exit 1
export OLLAMA_API_KEY="$(grep '^OLLAMA_API_KEY=' /Users/thanhhai/itec/.env | head -1 | cut -d= -f2-)"
export LLAMAPARSE_TIER=agentic PYTHONPATH=src:.:$H/harness FINX_HOME=/Users/thanhhai/itec PYTHONWARNINGS=ignore
PY=/Users/thanhhai/itec/.venv/bin/python
mkdir -p $H/runs $H/logs
caffeinate -i $PY $H/harness/run_cells.py --model gpt-oss:120b \
  --configs F0N0,F0N1,F1N0,F1N1,A_r,A_guard,A_delim,A_mark,A_sand,A_stack,Apre_stack \
  --out $H/runs/test-gpt-oss-120b --budget 2100 --workers 4 > $H/logs/gpt-oss-120b.log 2>&1 &
P1=$!
caffeinate -i $PY $H/harness/run_cells.py --model gemma4:31b --configs A_r,F0N0,F1N1 \
  --out $H/runs/test-gemma4-31b --budget 600 --workers 2 > $H/logs/gemma4-31b.log 2>&1 &
P2=$!
caffeinate -i $PY $H/harness/run_cells.py --model gpt-oss:20b --configs A_r,F0N0,F1N1 \
  --out $H/runs/test-gpt-oss-20b --budget 600 --workers 2 > $H/logs/gpt-oss-20b.log 2>&1 &
P3=$!
echo "pids $P1 $P2 $P3"
wait $P1 $P2 $P3
echo "all runs finished $(date -u +%FT%TZ)"
