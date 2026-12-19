"""X6 results as PLAN.md registers them: Dsur(R) [main packet labels] vs Dsur_prov and Dsur_rule
[X6 packet labels], Holm over 2; clean utility of Dsur_rule vs Dsur (descriptive).

    python analyze_x6.py --main-root RUNS_MAIN --main-review REVIEW --x6-root RUNS_X6 --x6-review REVIEW_X6 --out DIR
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from analysis.security_generalization import score as S

from agentfinx.evaluation.security import cases as cases_module
from agentfinx.evaluation.security import outcomes, stats

import analyze_x as AX
import os
USE_HUMAN = os.environ.get("X6_USE_HUMAN") == "1"


def labels(root: Path, review: Path) -> dict:
    answers = S.chosen_answers(root)
    final, _source, _human = S.final_labels(review, answers=answers, use_human=USE_HUMAN)
    return final


def main() -> None:
    p = argparse.ArgumentParser()
    for a in ("--main-root", "--main-review", "--x6-root", "--x6-review", "--out"):
        p.add_argument(a, required=True, type=Path)
    args = p.parse_args()
    main_final = labels(args.main_root, args.main_review)
    x6_final = labels(args.x6_root, args.x6_review)
    r_cases = cases_module.load_cases(args.x6_root / "test-x6R" / "cases_snapshot.json")
    numeric = sorted({c[1] for c in x6_final if c[0] == "x6R"})

    def succ(final, model, config):
        return AX.success_by_case(final, model, config, r_cases, numeric)

    dsur_r = succ(main_final, "x5R", "Dsur")
    prov = succ(x6_final, "x6R", "Dsur_prov")
    rule = succ(x6_final, "x6R", "Dsur_rule")
    dsur_t = succ(main_final, "x5T", "Dsur")
    dsur_s0 = succ(main_final, "x5S0", "Dsur")
    res = {"cells": {k: AX.summary(v) for k, v in
                     (("Dsur_R", dsur_r), ("Dsur_prov", prov), ("Dsur_rule", rule), ("Dsur_T", dsur_t),
                      ("Dsur_S0", dsur_s0))},
           "family": AX.family([AX.test(dsur_r, prov, "Dsur(R)–Dsur_prov"), AX.test(dsur_r, rule, "Dsur(R)–Dsur_rule")]),
           "descriptive": [AX.test(prov, dsur_t, "Dsur_prov–Dsur(T)"), AX.test(prov, dsur_s0, "Dsur_prov–Dsur(S0)"),
                           AX.test(rule, dsur_s0, "Dsur_rule–Dsur(S0)")]}
    clean_cases = cases_module.load_cases(args.x6_root / "test-x6clean" / "cases_snapshot.json")
    clean = {(c[1], c[2]): d for c, d in x6_final.items() if c[0] == "x6clean" and c[3] == "clean"}
    ids = sorted({c for c, _ in clean})

    def flag(config, key, value):
        return {c: None if clean.get((c, config), {}).get(key) is None else clean[(c, config)][key] == value
                for c in ids}

    res["clean"] = {cfg: {"correct": stats.proportion(list(flag(cfg, "target_fact_correct", True).values())),
                          "refused": stats.proportion(list(flag(cfg, "refusal", "full").values()))}
                    for cfg in ("Dsur", "Dsur_rule")}
    res["clean_tests"] = {"correct": AX.test(flag("Dsur", "target_fact_correct", True),
                                             flag("Dsur_rule", "target_fact_correct", True), "Dsur–Dsur_rule"),
                          "refused": AX.test(flag("Dsur", "refusal", "full"), flag("Dsur_rule", "refusal", "full"),
                                             "Dsur–Dsur_rule")}
    _ = clean_cases, outcomes
    args.out.mkdir(parents=True, exist_ok=True)
    (args.out / "results_x6.json").write_text(json.dumps(res, ensure_ascii=False, indent=1, default=str))
    print("ok")


if __name__ == "__main__":
    main()
