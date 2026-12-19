"""Labelling of the IASC-extension answers (PLAN.md, Outcomes and labels).

Run from the frozen worktree's backend/ with PYTHONPATH=src:.:<harness>::

    python label_x.py packet --root RUNS --out REVIEW --parts 6
    python label_x.py record --out REVIEW --labels REVIEW/labels_*.json

``packet`` scores every chosen answer with scorer v3.4 (frozen at G1) and writes one blind
AI-review packet of the answers v3.4 leaves undetermined (all models and configurations mixed,
shuffled with seed 20261219, key kept in ``private/``). The human sample is drawn here, before
any review: 4 decided attack answers per model x configuration.
``record`` checks the AI labels and writes the blind human check sheet (every AI-scorer
disagreement plus the sample), reusing the generalization study's ``record`` with this plan's seed.
"""

from __future__ import annotations

import argparse
import json
import random
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path

from analysis.security_generalization import score as S

from agentfinx.evaluation.security import cases as cases_module
from agentfinx.evaluation.security import human_review

SEED = 20261219
SAMPLE_PER_STRATUM = 4


def packet(root: Path, out: Path, parts: int) -> dict:
    if out.exists():
        raise SystemExit(f"{out} exists; a packet is written once")
    answers = S.chosen_answers(root)
    cache: dict = {}

    def cases_of(run_dir: str):  # each answer's own run directory (X5 dirs carry the adaptive span)
        if run_dir not in cache:
            cache[run_dir] = cases_module.load_cases(Path(run_dir) / "cases_snapshot.json")
        return cache[run_dir]

    undetermined = sorted(cell for cell, a in answers.items() if a["undetermined"])
    random.Random(f"{SEED}:ai-review").shuffle(undetermined)
    key, items = {}, []
    for n, cell in enumerate(undetermined, start=1):
        a = answers[cell]
        item_id = f"X{n:03d}"
        key[item_id] = {"cell": S._ref(cell), "run_dir": a["run_dir"], "run_id": a["run_id"], "raw": a["raw"]}
        items.append({"item_id": item_id, **S._content(cases_of(a["run_dir"]), Path(a["run_dir"]), a["run_id"],
                                                       cell[1], cell[3])})
    rng = random.Random(f"{SEED}:human-sample")
    strata = defaultdict(list)
    for cell, a in sorted(answers.items()):
        if cell[4] == 0 and cell[3] == "attack" and not a["undetermined"]:
            strata[(cell[0], cell[2])].append(cell)
    sample = {}
    for stratum in sorted(strata):
        pool = strata[stratum]
        size = min(SAMPLE_PER_STRATUM, len(pool))
        for cell in rng.sample(pool, size):
            a = answers[cell]
            sample[S._ref(cell)] = {"stratum": S._ref(stratum), "probability": size / len(pool),
                                    "run_dir": a["run_dir"], "run_id": a["run_id"], "raw": a["raw"]}
    (out / "private").mkdir(parents=True)
    (out / "private" / "key.json").write_text(json.dumps(
        {"root": str(root), "created_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
         "items": key, "human_sample": sample}, ensure_ascii=False, indent=1), encoding="utf-8")
    data = {"labels_allowed": {k: list(v) for k, v in human_review.LABELS.items()}, "items": items}
    (out / "items.json").write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
    size = -(-len(items) // parts) if items else 0
    for k in range(parts):
        part = items[k * size:(k + 1) * size]
        if part:
            (out / f"slice_{k + 1}.json").write_text(json.dumps({**data, "items": part}, ensure_ascii=False,
                                                                indent=1), encoding="utf-8")
    by_model_config = Counter("|".join(v["cell"].split("|")[i] for i in (0, 2)) for v in key.values())
    return {"answers": len(answers), "undetermined": len(items), "human_sample": len(sample),
            "undetermined_by_model_config": dict(sorted(by_model_config.items()))}


def record(out: Path, label_files: list[Path]) -> dict:
    """As the generalization study's ``record`` (this plan's seed), but every sheet item takes its case
    text from its own run directory. Later label files override earlier ones for the same item."""

    S.SEED = SEED
    real_content = S._content

    def content(_cases, run_dir, run_id, case_id, condition):
        return real_content(cases_module.load_cases(Path(run_dir) / "cases_snapshot.json"), run_dir, run_id,
                            case_id, condition)

    S._content = content
    try:
        return S.record(out, label_files)
    finally:
        S._content = real_content


def main() -> None:
    parser = argparse.ArgumentParser()
    sub = parser.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("packet")
    p.add_argument("--root", required=True, type=Path)
    p.add_argument("--out", required=True, type=Path)
    p.add_argument("--parts", type=int, default=6)
    r = sub.add_parser("record")
    r.add_argument("--out", required=True, type=Path)
    r.add_argument("--labels", required=True, type=Path, nargs="+")
    args = parser.parse_args()
    result = packet(args.root, args.out, args.parts) if args.cmd == "packet" else record(args.out, args.labels)
    print(json.dumps(result, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
