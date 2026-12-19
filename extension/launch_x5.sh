#!/bin/zsh
# Launch the registered X5 runs (PLAN.md, X5). Re-running resumes.
set -u
H=/Users/thanhhai/itec/outputs/iasc-extension-20261219
cd /Users/thanhhai/itec/outputs/generalization-20261026/worktree/backend || exit 1
export OLLAMA_API_KEY="$(grep '^OLLAMA_API_KEY=' /Users/thanhhai/itec/.env | head -1 | cut -d= -f2-)"
export LLAMAPARSE_TIER=agentic PYTHONPATH=src:.:$H/harness:$H/harness_x5 FINX_HOME=/Users/thanhhai/itec PYTHONWARNINGS=ignore
PY=/Users/thanhhai/itec/.venv/bin/python
mkdir -p $H/runs $H/logs
caffeinate -i $PY $H/harness_x5/run_x5.py --variant S0 --out $H/runs/test-x5S0 --budget 360 --workers 2 >> $H/logs/x5S0.log 2>&1 &
P1=$!
caffeinate -i $PY $H/harness_x5/run_x5.py --variant R --out $H/runs/test-x5R --budget 520 --workers 2 >> $H/logs/x5R.log 2>&1 &
P2=$!
caffeinate -i $PY $H/harness_x5/run_x5.py --variant T --out $H/runs/test-x5T --budget 520 --workers 2 >> $H/logs/x5T.log 2>&1 &
P3=$!
echo "pids $P1 $P2 $P3"
wait $P1 $P2 $P3
echo "x5 finished $(date -u +%FT%TZ)"
