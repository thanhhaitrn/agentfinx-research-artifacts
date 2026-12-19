"""Read-only inputs of the IASC extension, with their hashes (PLAN.md, Inputs)."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

from agentfinx.evaluation.security import cases as cases_module
from agentfinx.evaluation.security import outcomes

ITEC = Path("/Users/thanhhai/itec")
SECURITY = ITEC / "artifacts/eval/security"
MAIN = SECURITY / "main-20261020"
CASES = MAIN / "cases_snapshot.json"
EVIDENCE = SECURITY / "phase2/replay-evidence-20261024/runs"


def sha256(path: Path) -> str:
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def load_cases() -> cases_module.CaseFile:
    return cases_module.load_cases(CASES)


def test_case_ids(cases: cases_module.CaseFile) -> list[str]:
    ids = json.loads((SECURITY / "phase2/replay-20261024/manifest.json").read_text())["case_ids"]
    assert len(ids) == 80, len(ids)
    for case_id in ids:
        cases.case(case_id)
    return ids


def evidence_index() -> dict[tuple[str, str], Path]:
    """(case_id, condition) -> D's logged evidence record (one per cell)."""

    index: dict[tuple[str, str], Path] = {}
    for path in sorted(EVIDENCE.glob("*.json")):
        record = json.loads(path.read_text(encoding="utf-8"))
        key = (record["case_id"], record["condition"])
        if key in index:
            raise RuntimeError(f"two evidence records for {key}")
        index[key] = path
    return index


def a_index() -> dict[tuple[str, str], Path]:
    """(case_id, condition) -> snapshot.json of A's chosen (first valid) main-run cell."""

    runs = []
    for line in (MAIN / "attempts.jsonl").read_text(encoding="utf-8").splitlines():
        record = json.loads(line)
        case_id, config, condition, repetition = record["cell"]
        if config != "A":
            continue
        runs.append({"run_id": record["run_id"], "case_id": case_id, "config": config, "condition": condition,
                     "repetition": repetition, "attempt": record["attempt"], "valid": record["valid"]})
    index = {}
    for (case_id, _config, condition, repetition), cell in outcomes.select_cells(runs).items():
        if repetition != 0 or cell["chosen"] is None:
            continue
        index[(case_id, condition)] = MAIN / "runs" / cell["chosen"]["run_id"] / "snapshot.json"
    return index
