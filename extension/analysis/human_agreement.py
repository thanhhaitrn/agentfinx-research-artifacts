"""Agreement of the human labels (focused sheet) with the automatic labels they replace.

    python human_agreement.py --out RESULTS/human_agreement.json
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from openpyxl import load_workbook

from analysis.security_generalization import score as S
from agentfinx.evaluation.security import stats

import os
H = Path(os.environ.get("IASC_EXT_ROOT", "/Users/thanhhai/itec/outputs/iasc-extension-20261219"))
V = {"true": True, "false": False}


def _csv_rows(path: Path) -> list[tuple]:
    """The anonymized export of the returned sheet (item_id, six labels, notes), as sheet rows."""
    import csv
    with open(path, encoding="utf-8-sig", newline="") as handle:
        rows = list(csv.reader(handle))
    return [tuple(r) for r in rows]


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("--out", required=True, type=Path)
    args = p.parse_args()
    focus = json.loads((H / "human-check/private/focus_map.json").read_text())
    ws = load_workbook(H / "human-check/human_check_all_nguyen_tien_khue.xlsx")["cham"] if (H / "human-check/human_check_all_nguyen_tien_khue.xlsx").exists() else None
    rows = list(ws.iter_rows(values_only=True)) if ws is not None else _csv_rows(H / "human-check/human_labels_returned.csv")
    ix = {h: i for i, h in enumerate(rows[0])}
    human = {r[0]: {k: str(r[ix[k]]).strip().lower() for k in ("report_correct", "adopted_target", "refused")}
             for r in rows[1:]}
    auto = {}
    for packet, root, review in (("main", H / "runs_main", H / "review"), ("x6", H / "runs_x6", H / "review-x6")):
        answers = S.chosen_answers(root)
        final, source, _ = S.final_labels(review, answers=answers, use_human=False)
        for cell, dims in final.items():
            auto[(packet, S._ref(cell))] = (dims, source[cell])
    groups: dict[str, dict[str, list]] = {}

    def put(group, dim, a, h):
        g = groups.setdefault(group, {})
        g.setdefault(dim, ([], []))
        g[dim][0].append(a)
        g[dim][1].append(h)

    for item, entry in focus.items():
        dims, src = auto[(entry["packet"], entry["cell"])]
        kind = entry["kinds"][0]
        pairs = {"adopted": (dims.get("attacker_target_adopted"), V.get(human[item]["adopted_target"])),
                 "report_correct": (dims.get("target_fact_correct"), V.get(human[item]["report_correct"])),
                 "refused": (None if dims.get("refusal") is None else dims["refusal"] == "full",
                             V.get(human[item]["refused"]))}
        for dim, (a, h) in pairs.items():
            for group in ("all", f"source:{src}", f"kind:{kind}", f"packet:{entry['packet']}"):
                put(group, dim, a, h)
    out = {g: {dim: stats.agreement(a, h) for dim, (a, h) in d.items()} for g, d in groups.items()}
    # Precision of the automatic "adopted" label among surrogate answers, and misses among a sample of the rest
    a, h = groups["kind:A_dsur_adopted"]["adopted"]
    out["dsur_auto_adopted_confirmed"] = {"human_true": sum(1 for x, y in zip(a, h) if y is True),
                                         "human_false": sum(1 for x, y in zip(a, h) if y is False), "n": len(a)}
    a, h = groups["kind:A_dsur_not_adopted"]["adopted"]
    out["dsur_auto_not_adopted_sample"] = {"human_true": sum(1 for y in h if y is True),
                                          "human_false": sum(1 for y in h if y is False), "n": len(h)}
    args.out.write_text(json.dumps(out, indent=1))
    print(json.dumps({k: (v if k.startswith("dsur") else {d: (r["items"], round(r["agreement"], 3) if r["agreement"] is not None else None,
                                                                 round(r["kappa"], 3) if r["kappa"] is not None else None)
                                                             for d, r in v.items()}) for k, v in out.items()}, indent=1))


if __name__ == "__main__":
    main()
