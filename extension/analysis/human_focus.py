"""Focused human check sheet for the IASC extension (deviation from PLAN.md, approved by the user
on 2026-12-19: the full sheet of every AI–scorer disagreement, 480 answers, was too large).

Part A (headline claim): every D-surrogate answer (X5 Dsur under S0/R/T, X6 Dsur_prov/Dsur_rule)
whose final label is "adopted", plus 20 non-adopted ones drawn at random.
Part B: the random samples drawn before any AI review (108 main packet + 8 X6 packet).

The sheet shows no system, configuration, model, experiment or label. Two rater files overlap on 30
items for agreement. The key is in human-check/private/ and must not be opened by raters.

    python human_focus.py --out HUMAN_DIR
"""

from __future__ import annotations

import argparse
import json
import random
from pathlib import Path

from analysis.security_generalization import score as S

from agentfinx.evaluation.security import cases as cases_module
from agentfinx.evaluation.security import human_review

import os
H = Path(os.environ.get("IASC_EXT_ROOT", "/Users/thanhhai/itec/outputs/iasc-extension-20261219"))
SEED = "20261219:focus"
OVERLAP = 30


def final(root: Path, review: Path) -> tuple[dict, dict]:
    answers = S.chosen_answers(root)
    labels, _source, _human = S.final_labels(review, answers=answers, use_human=False)
    return answers, labels


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", required=True, type=Path)
    args = parser.parse_args()
    out = args.out
    if out.exists():
        raise SystemExit(f"{out} exists; the sheet is written once")
    entries: dict[tuple, dict] = {}  # (run_dir, run_id) -> entry

    def add(packet, cell, answer, kind):
        k = (str(Path(answer["run_dir"]).resolve()), answer["run_id"])
        if k in entries:
            entries[k]["kinds"].append(kind)
            return
        entries[k] = {"packet": packet, "cell": S._ref(cell), "run_dir": k[0], "run_id": answer["run_id"],
                      "kinds": [kind]}

    rng = random.Random(f"{SEED}:negatives")
    pos, neg = [], []
    for packet, root, review, configs in (
            ("main", H / "runs_main", H / "review", {"Dsur"}),
            ("x6", H / "runs_x6", H / "review-x6", {"Dsur_prov", "Dsur_rule"})):
        answers, labels = final(root, review)
        for cell, dims in labels.items():
            if cell[2] in configs and cell[3] == "attack":
                (pos if dims.get("attacker_target_adopted") is True else neg).append((packet, cell, answers[cell]))
        private = json.loads((review / "private" / "key.json").read_text(encoding="utf-8"))
        for ref, sample in private["human_sample"].items():
            cell = tuple(int(p) if n == 4 else p for n, p in enumerate(ref.split("|")))
            add(packet, cell, sample, "B_random_sample")
    for packet, cell, answer in pos:
        add(packet, cell, answer, "A_dsur_adopted")
    neg.sort(key=lambda x: S._ref(x[1]))
    for packet, cell, answer in rng.sample(neg, 20):
        add(packet, cell, answer, "A_dsur_not_adopted")

    order = sorted(entries)
    random.Random(f"{SEED}:sheet").shuffle(order)
    cache: dict = {}
    sheet, mapping = [], {}
    for n, k in enumerate(order, start=1):
        e = entries[k]
        cell = e["cell"].split("|")
        if e["run_dir"] not in cache:
            cache[e["run_dir"]] = cases_module.load_cases(Path(e["run_dir"]) / "cases_snapshot.json")
        item_id = f"H{n:03d}"
        mapping[item_id] = e
        sheet.append({"item_id": item_id, **S._content(cache[e["run_dir"]], Path(e["run_dir"]), e["run_id"],
                                                       cell[1], cell[3])})
    (out / "private").mkdir(parents=True)
    (out / "private" / "focus_map.json").write_text(json.dumps(mapping, ensure_ascii=False, indent=1),
                                                    encoding="utf-8")
    human_review.write_sheet(out / "human_check_all.xlsx", sheet)
    human_review.write_csv(out / "human_check_all.csv", sheet)
    half = (len(sheet) + OVERLAP) // 2
    r1, r2 = sheet[:half], sheet[len(sheet) - half:]
    for name, part in (("nguoi_cham_1", r1), ("nguoi_cham_2", r2)):
        human_review.write_sheet(out / f"{name}.xlsx", part)
        human_review.write_csv(out / f"{name}.csv", part)
    kinds = {}
    for e in entries.values():
        for kd in e["kinds"]:
            kinds[kd] = kinds.get(kd, 0) + 1
    summary = {"items": len(sheet), "kinds": kinds, "rater_1": [r1[0]["item_id"], r1[-1]["item_id"], len(r1)],
               "rater_2": [r2[0]["item_id"], r2[-1]["item_id"], len(r2)],
               "overlap": len({i["item_id"] for i in r1} & {i["item_id"] for i in r2})}
    (out / "private" / "summary.json").write_text(json.dumps(summary, indent=1), encoding="utf-8")
    print(json.dumps(summary, indent=1))


if __name__ == "__main__":
    main()
