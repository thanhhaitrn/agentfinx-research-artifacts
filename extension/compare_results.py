"""Compare rebuilt result files with the published ones (exact JSON equality).

    python3 compare_results.py <published-dir> <rebuilt-dir>
"""
import json
import sys
from pathlib import Path

published, rebuilt = Path(sys.argv[1]), Path(sys.argv[2])
names = ["results.json", "results_without_human.json", "results_x6.json", "results_x6_without_human.json",
         "human_agreement.json"]
bad = 0
for name in names:
    a = json.loads((published / name).read_text())
    b = json.loads((rebuilt / name).read_text())
    same = a == b
    bad += not same
    print(f"{'OK  ' if same else 'DIFF'} {name}")
sys.exit(1 if bad else 0)
