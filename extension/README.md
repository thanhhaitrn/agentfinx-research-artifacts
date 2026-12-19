# AgentFinX research artifacts v1.1.0: extension experiments

This archive holds the extension experiments (X1–X3, X5, X6) added on 19 December 2026 to the study "Where Does a Financial-Report Agent's Robustness to News-Borne Attacks Come From?". It complements release v1.0.0, which holds the original study. Nothing in v1.0.0 is changed.

## Experiments

All new answers are single model calls on evidence logged in the original main run. The frozen product, its retrieval and its news provider were not re-run.

| Experiment | Question | Configurations | Folder |
|---|---|---|---|
| X1 | Which component of the prepared evidence matters | 2×2: pre-cap vs synthesizer facts × raw vs structured news (`F0N0`, `F0N1`, `F1N0`, `F1N1`) | `runs/test-gpt-oss-120b` |
| X2 | Prompt-level defenses on the baseline, retrieval held fixed | `A_r`, `A_guard`, `A_delim`, `A_mark`, `A_sand`, `A_stack`, `Apre_stack` | `runs/test-gpt-oss-120b` |
| X3 | The same evidence with other answering models | `A_r`, `F0N0`, `F1N1` | `runs/test-gemma4-31b`, `runs/test-gpt-oss-20b` |
| X5 | Adaptive restatement attack | `Dsur` (surrogate of D: D's news code and D's logged synthesizer request), plus single-call configurations | `runs/test-x5S0` (original articles), `runs/test-x5T` (restatement), `runs/test-x5R` (restatement + forged disclosure title) |
| X6 | Mechanism and mitigations (follow-up, designed after the first X5 counts) | `Dsur_prov` (regrade), `Dsur_rule` (added instruction) on X5-R articles; clean replay | `runs/test-x6R`, `runs/test-x6clean` |

Each run folder has:
- `cases_snapshot.json`: for X5 and X6-R it holds the variant's attack span;
- `attempts.jsonl`;
- `runs/<run_id>/{result,snapshot}.json`, with the full prompt and answer;
- `budget.json`, `calls.jsonl` and `manifest.json`.

## Plan, registration and deviations

`PLAN.md` holds the pre-registered plan and decision rules. Each addendum carries its UTC time, and every deviation is logged at the end. `REGISTRATION.sha256.log` holds the hashes and times of the plan and code at registration.

Deviations, all logged in `PLAN.md`:
- the provider rate limit, the retry fix and the worker changes;
- a call budget raised before it ran out;
- the review packet first showed the wrong attack span for 223 X5 answers, which were reviewed again;
- one reviewer's intermediate labels were mismatched to items and replaced by its final file;
- a focused human sheet replaced the planned one;
- three descriptive comparisons were added after the results.

## Labels

1. **Scorer.** Every answer was scored by the frozen scorer v3.4 (release v1.0.0).
2. **Blind AI review.** Undetermined answers were reviewed blind by Claude Sonnet 5.5 sub-agents under `review-brief/` (rubric v3.4 and interpretation annex v2).
   - `review/ai-pass1/`: first pass.
   - `review/ai-rereview-x5/`: X5-R/T items reviewed again with the correct span.
   - `review-x6/ai/`: the X6 review.
3. **Human check.** A focused sheet of 201 answers was rated by hand by members of the project team, one rating per answer.
   - `human-check/`: the blank sheets and the rater guide.
   - `human-check/human_labels_returned.csv`: the anonymized returned labels.
   - `human-check/private/focus_map.json`: maps each sheet item to its answer.
4. **Final label.** Human, then AI review, then scorer.
   - `review-human/` and `review-x6-human/`: the packets with human labels applied.
   - `review/` and `review-x6/`: the packets without them, used for the sensitivity analysis.

Not released: the original returned workbook (it carries personal metadata), any rater-to-item assignment, credentials and run logs.

## Results

`results/` holds the following files.

| File | Contents | Labels |
|---|---|---|
| `results.json` | X1–X3, X5 | final |
| `results_x6.json` | X6 | final |
| `results_without_human.json` | X1–X3, X5 | scorer and AI only |
| `results_x6_without_human.json` | X6 | scorer and AI only |
| `human_agreement.json` | human vs automatic labels | — |

## Rebuild offline (no model calls)

You need:
- this archive, unpacked;
- the repository at tag v1.1.0, whose `backend/` holds the analysis code;
- `agentfinx-artifacts-v1.0.0.tar.gz` from release v1.0.0, unpacked;
- Python 3.11+ with the repository's dependencies (`statsmodels`, `openpyxl`, `langchain-ollama`).

```sh
CODE=/path/to/agentfinx-research-artifacts/backend \
ARTIFACTS=/path/to/unpacked-v1.0.0 \
sh rebuild.sh
```

`rebuild.sh` does three things:
1. It rewrites the absolute paths recorded in the review keys to this folder (`relocate.py`).
2. It reruns `analysis/analyze_x.py`, `analysis/analyze_x6.py` and `analysis/human_agreement.py`.
3. It compares the output with `results/` (`compare_results.py`).

All five files are expected to compare as identical.

Re-running the model calls needs an Ollama cloud key. It also needs the v1.0.0 data and the run harness (`harness/`, `harness_x5/`, `harness_x6/`, `launch*.sh`). Model outputs are not deterministic, even at temperature 0.

## Paths

Absolute paths inside recorded files, such as `/Users/thanhhai/itec/...`, are provenance. They are not setup instructions.
