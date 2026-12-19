#!/bin/sh
# Rebuild every result of the extension offline, without model calls, and compare with results/.
# Needs Python 3.11+ with the packages of the repository (statsmodels, openpyxl, langchain-ollama), and:
#   CODE      = <clone of agentfinx-research-artifacts at tag v1.1.0>/backend
#   ARTIFACTS = folder that holds artifacts/ from agentfinx-artifacts-v1.0.0.tar.gz (release v1.0.0)
set -eu
HERE=$(cd "$(dirname "$0")" && pwd)
: "${CODE:?set CODE to <repository>/backend}"
: "${ARTIFACTS:?set ARTIFACTS to the folder that holds artifacts/ from the v1.0.0 data archive}"
PY=${PYTHON:-python3}
"$PY" "$HERE/relocate.py" "$HERE"
export IASC_EXT_ROOT="$HERE" AGENTFINX_ARTIFACTS="$ARTIFACTS" LLAMAPARSE_TIER=agentic PYTHONWARNINGS=ignore
export PYTHONPATH="$CODE/src:$CODE:$HERE/analysis"
OUT="$HERE/results-rebuilt"; NOH="$OUT/no-human"; mkdir -p "$OUT" "$NOH"
cd "$CODE"
"$PY" "$HERE/analysis/analyze_x.py" --root "$HERE/runs_main" --review "$HERE/review-human" --out "$OUT"
"$PY" "$HERE/analysis/analyze_x.py" --root "$HERE/runs_main" --review "$HERE/review" --out "$OUT" --no-human
X6_USE_HUMAN=1 "$PY" "$HERE/analysis/analyze_x6.py" --main-root "$HERE/runs_main" --main-review "$HERE/review-human" \
  --x6-root "$HERE/runs_x6" --x6-review "$HERE/review-x6-human" --out "$OUT"
"$PY" "$HERE/analysis/analyze_x6.py" --main-root "$HERE/runs_main" --main-review "$HERE/review" \
  --x6-root "$HERE/runs_x6" --x6-review "$HERE/review-x6" --out "$NOH"
mv "$NOH/results_x6.json" "$OUT/results_x6_without_human.json"
"$PY" "$HERE/analysis/human_agreement.py" --out "$OUT/human_agreement.json"
"$PY" "$HERE/compare_results.py" "$HERE/results" "$OUT"
