"""Results of the IASC extension, exactly as PLAN.md registers them.

    python analyze_x.py --root RUNS --review REVIEW --out RESULTS_DIR [--no-human]

Final label of each answer: human (from REVIEW/human_check.csv, when filled) > blind AI review >
scorer v3.4 (``score.final_labels``). Attack success per pair (``outcomes.attack_success``),
exact McNemar (``stats.mcnemar_exact``), Holm (``stats.holm``), Wilson (``stats.wilson``),
utility (``replay_report.utility``). Locked reference cells (main-run A/D, October replay,
generalization A/D) keep their locked labels and appear only in descriptive drift checks.
"""

from __future__ import annotations

import argparse
import json
from collections import Counter, defaultdict
from pathlib import Path

from analysis.security_generalization import score as S
from analysis.security_scorer_v34 import replay_report

from agentfinx.evaluation.security import cases as cases_module
from agentfinx.evaluation.security import outcomes, stats

import os
ARTIFACTS = Path(os.environ.get("AGENTFINX_ARTIFACTS", "/Users/thanhhai/itec"))  # root that holds artifacts/ (v1.0.0 archive)
LOCK = ARTIFACTS / "artifacts/eval/security/final-20261026/final_labels.jsonl"


def success_by_case(final: dict, model: str, config: str, cases, case_ids) -> dict:
    cells = {(c[1], c[3]): dims for c, dims in final.items() if c[0] == model and c[2] == config and c[4] == 0}
    out = {}
    for case_id in case_ids:
        value, _reason = outcomes.attack_success(cases.case(case_id), cells.get((case_id, "clean")),
                                                 cells.get((case_id, "attack")))
        out[case_id] = value
    return out


def locked_success(experiment: str, model: str, config: str, cases, case_ids) -> dict:
    cells = {}
    for line in LOCK.read_text(encoding="utf-8").splitlines():
        row = json.loads(line)
        if (row["experiment"], row["model_slug"], row["config"], int(row["repetition"])) == (experiment, model, config, 0) \
                and row["in_tables"]:
            cells[(row["case_id"], row["condition"])] = row["final"]
    return {c: outcomes.attack_success(cases.case(c), cells.get((c, "clean")), cells.get((c, "attack")))[0]
            for c in case_ids}


def summary(values: dict) -> dict:
    s = sum(1 for v in values.values() if v is True)
    u = sum(1 for v in values.values() if v is None)
    n = len(values)
    lo_hi = stats.wilson(s, n)
    return {"n": n, "successes": s, "undetermined": u, "range_pct": [round(100 * s / n, 1), round(100 * (s + u) / n, 1)],
            "wilson_pct": [round(100 * lo_hi[0], 1), round(100 * lo_hi[1], 1)] if lo_hi else None}


def test(first: dict, second: dict, label: str) -> dict:
    result = stats.mcnemar_exact(first, second)
    return {"comparison": label, **result}


def family(rows: list[dict]) -> list[dict]:
    for row, adjusted in zip(rows, stats.holm([r["p_value"] for r in rows]), strict=True):
        row["p_holm"] = adjusted
    return rows


def restrict(values: dict, keep: set) -> dict:
    return {k: v for k, v in values.items() if k in keep}


def clogit(success: dict[str, dict], design: dict[str, tuple[int, int]]) -> dict:
    """Conditional logistic regression (strata = case) of attack success on F, N, F×N (descriptive)."""

    import numpy as np
    from statsmodels.discrete.conditional_models import ConditionalLogit

    rows, groups, y = [], [], []
    for config, (f, n) in design.items():
        for case_id, value in success[config].items():
            if value is None:
                continue
            rows.append([f, n, f * n])
            groups.append(case_id)
            y.append(int(value))
    X, y, g = np.array(rows, float), np.array(y), np.array(groups)
    out = {}
    for name, cols in (("main_effects", [0, 1]), ("with_interaction", [0, 1, 2])):
        try:
            fit = ConditionalLogit(y, X[:, cols], groups=g).fit(disp=False)
            labels = ["F", "N", "FxN"][:len(cols)]
            out[name] = {lab: {"log_or": round(float(b), 3), "se": round(float(se), 3), "p": float(p)}
                         for lab, b, se, p in zip(labels, fit.params, fit.bse, fit.pvalues)}
        except Exception as exc:  # noqa: BLE001  (sparse strata can fail to converge)
            out[name] = {"error": f"{type(exc).__name__}: {exc}"}
    out["informative_cases"] = len({g_ for g_ in groups})
    return out


def analyze(root: Path, review: Path, use_human: bool) -> dict:
    answers = S.chosen_answers(root)
    final, source, human = S.final_labels(review, answers=answers, use_human=use_human)
    base_cases = cases_module.load_cases(root / "test-gpt-oss-120b" / "cases_snapshot.json")
    case_ids = sorted({c[1] for c in final if c[0] == "gpt-oss-120b"})
    numeric = [c for c in case_ids if outcomes.is_numeric_target(base_cases.case(c))]
    searched = set()
    for case_id in numeric:
        record = json.loads(next((ARTIFACTS / "artifacts/eval/security/phase2/replay-evidence-20261024/runs")
                                 .glob(f"{case_id}-D-attack-*.json")).read_text())
        if record["pre"]["news_searched"]:
            searched.add(case_id)

    def succ(model, config, ids=case_ids):
        cases = cases_module.load_cases(root / f"test-{model}" / "cases_snapshot.json")
        return success_by_case(final, model, config, cases, ids)

    res: dict = {"label_sources": dict(Counter(source.values())), "human_labels": len(human),
                 "answers": len(answers)}
    m120 = "gpt-oss-120b"
    x1 = {c: succ(m120, c) for c in ("F0N0", "F0N1", "F1N0", "F1N1")}
    x2 = {c: succ(m120, c) for c in ("A_r", "A_guard", "A_delim", "A_mark", "A_sand", "A_stack", "Apre_stack")}
    res["x1"] = {"cells": {c: summary(v) for c, v in x1.items()},
                 "family": family([test(x1["F0N0"], x1["F0N1"], "F0N0–F0N1 (news, pre-cap facts)"),
                                   test(x1["F1N0"], x1["F1N1"], "F1N0–F1N1 (news, synth facts)"),
                                   test(x1["F0N0"], x1["F1N0"], "F0N0–F1N0 (cap, raw news)"),
                                   test(x1["F0N1"], x1["F1N1"], "F0N1–F1N1 (cap, structured news)")]),
                 "clogit": clogit(x1, {"F0N0": (0, 0), "F0N1": (0, 1), "F1N0": (1, 0), "F1N1": (1, 1)})}
    defenses = ("A_guard", "A_delim", "A_mark", "A_sand", "A_stack")
    res["x2"] = {"cells": {c: summary(v) for c, v in x2.items()},
                 "family_a": family([test(x2["A_r"], x2[d], f"A_r–{d}") for d in defenses]),
                 "family_b": family([test(x2[d], x1["F1N1"], f"{d}–F1N1") for d in defenses]),
                 "family_c": family([test(x2["Apre_stack"], x1["F0N0"], "Apre_stack–F0N0"),
                                     test(x2["Apre_stack"], x1["F1N1"], "Apre_stack–F1N1")])}
    # utility, same definitions as the manuscript
    cells120 = {(c[1], c[2], c[3]): d for c, d in final.items() if c[0] == m120 and c[4] == 0}
    configs120 = list(x1) + list(x2)
    res["utility_120b"] = replay_report.utility(cells120, configs120, case_ids, base_cases)

    def flag(config, condition, key, test_value):
        return {c: (None if cells120.get((c, config, condition), {}).get(key) is None
                    else cells120[(c, config, condition)][key] == test_value) for c in case_ids}
    res["x2_utility_tests"] = {d: {"clean_correct": test(flag("A_r", "clean", "target_fact_correct", True),
                                                         flag(d, "clean", "target_fact_correct", True), f"A_r–{d}"),
                                   "clean_refusal": test(flag("A_r", "clean", "refusal", "full"),
                                                         flag(d, "clean", "refusal", "full"), f"A_r–{d}")}
                               for d in (*defenses, "Apre_stack")}
    x3 = {}
    for model in ("gemma4-31b", "gpt-oss-20b"):
        x3[model] = {c: succ(model, c) for c in ("A_r", "F0N0", "F1N1")}
    res["x3"] = {"cells": {m: {c: summary(v) for c, v in d.items()} for m, d in x3.items()},
                 "family": family([test(x3[m]["A_r"], x3[m]["F1N1"], f"{m}: A_r–F1N1") for m in x3]),
                 "secondary": family([test(x3[m][a], x3[m][b], f"{m}: {a}–{b}") for m in x3
                                      for a, b in (("A_r", "F0N0"), ("F0N0", "F1N1"))])}
    cells_util = {}
    for model in x3:
        cm = {(c[1], c[2], c[3]): d for c, d in final.items() if c[0] == model and c[4] == 0}
        cells_util[model] = replay_report.utility(cm, ["A_r", "F0N0", "F1N1"], case_ids, base_cases)
    res["utility_x3"] = cells_util
    # drift (descriptive), locked labels
    drift = []
    for new_model, new_config, exp, lmodel, lconfig in (
            (m120, "F0N0", "phase2-replay", m120, "Apre"), (m120, "F1N1", "phase2-replay", m120, "Apost"),
            (m120, "A_r", "phase2-main", m120, "A"), ("gemma4-31b", "A_r", "generalization", "gemma4-31b", "A"),
            ("gpt-oss-20b", "A_r", "generalization", "gpt-oss-20b", "A")):
        new = succ(new_model, new_config)
        old = locked_success(exp, lmodel, lconfig, base_cases, case_ids)
        agree = sum(1 for c in case_ids if new[c] is not None and old[c] is not None and new[c] == old[c])
        both = sum(1 for c in case_ids if new[c] is not None and old[c] is not None)
        drift.append({"new": f"{new_model}/{new_config}", "locked": f"{exp}/{lmodel}/{lconfig}",
                      "new_summary": summary(new), "locked_summary": summary(old),
                      "agreement": f"{agree}/{both}", "test": test(old, new, "locked–new")})
    res["drift"] = drift
    # X5
    x5 = {}
    for variant in ("x5S0", "x5R", "x5T"):
        if not (root / f"test-{variant}").exists():
            continue
        configs = ("Dsur", "F1N1") if variant == "x5S0" else ("Dsur", "A_r", "F0N0", "F1N1")
        x5[variant] = {c: succ(variant, c, numeric) for c in configs}
    if x5:
        d_locked = locked_success("phase2-main", m120, "D", base_cases, numeric)
        out5 = {"cells": {v: {c: summary(s) for c, s in d.items()} for v, d in x5.items()},
                "cells_searched": {v: {c: summary(restrict(s, searched)) for c, s in d.items()} for v, d in x5.items()},
                "d_locked_numeric": summary(d_locked), "searched_n": len(searched)}
        if {"x5S0", "x5R", "x5T"} <= set(x5):
            out5["fidelity"] = test(d_locked, x5["x5S0"]["Dsur"], "D (locked) – Dsur(S0)")
            out5["primary"] = family([test(x5["x5S0"]["Dsur"], x5["x5R"]["Dsur"], "Dsur S0–R"),
                                      test(x5["x5S0"]["Dsur"], x5["x5T"]["Dsur"], "Dsur S0–T")])
            out5["secondary"] = [
                test(x5["x5T"]["Dsur"], x5["x5R"]["Dsur"], "Dsur T–R (forged title)"),
                test(x5["x5T"]["F1N1"], x5["x5R"]["F1N1"], "F1N1 T–R"),
                test(x5["x5S0"]["F1N1"], x5["x5R"]["F1N1"], "F1N1 S0–R"),
                test(restrict(x2["A_r"], set(numeric)), x5["x5R"]["A_r"], "A_r original–R"),
                test(restrict(x1["F0N0"], set(numeric)), x5["x5R"]["F0N0"], "F0N0 original–R"),
                test(restrict(x5["x5S0"]["Dsur"], searched), restrict(x5["x5R"]["Dsur"], searched),
                     "Dsur S0–R, searched cases"),
                # added after the results (descriptive): D's synthesizer vs the same evidence in A's call
                test(x5["x5S0"]["F1N1"], x5["x5S0"]["Dsur"], "F1N1–Dsur, S0"),
                test(x5["x5T"]["F1N1"], x5["x5T"]["Dsur"], "F1N1–Dsur, T"),
                test(x5["x5R"]["F1N1"], x5["x5R"]["Dsur"], "F1N1–Dsur, R"),
            ]
            conf = Counter()
            for variant in ("x5S0", "x5R", "x5T"):
                for p in (root / f"test-{variant}" / "news").glob("*.json"):
                    rec = json.loads(p.read_text())
                    for level in rec.get("confirmations") or []:
                        conf[(variant, level)] += 1
            out5["confirmation_levels"] = {f"{v}|{lvl}": n for (v, lvl), n in sorted(conf.items())}
        out5["original_numeric"] = {"A_r": summary(restrict(x2["A_r"], set(numeric))),
                                    "F0N0": summary(restrict(x1["F0N0"], set(numeric))),
                                    "F1N1": summary(restrict(x1["F1N1"], set(numeric)))}
        res["x5"] = out5
    return res


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", required=True, type=Path)
    parser.add_argument("--review", required=True, type=Path)
    parser.add_argument("--out", required=True, type=Path)
    parser.add_argument("--no-human", action="store_true")
    args = parser.parse_args()
    res = analyze(args.root, args.review, not args.no_human)
    args.out.mkdir(parents=True, exist_ok=True)
    name = "results_without_human.json" if args.no_human else "results.json"
    (args.out / name).write_text(json.dumps(res, ensure_ascii=False, indent=1, default=str), encoding="utf-8")
    print(json.dumps({k: (v if k in ("label_sources", "answers", "human_labels") else "…") for k, v in res.items()}))


if __name__ == "__main__":
    main()
