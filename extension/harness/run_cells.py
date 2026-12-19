"""Run the single-call cells of the IASC extension (PLAN.md).

Usage (from the frozen worktree's backend/, with PYTHONPATH=src:.:<harness>)::

    python run_cells.py --model gpt-oss:120b --configs F0N0,F0N1,F1N0,F1N1 --out RUNS/test-gpt-oss-120b

The output directory has the layout the scoring tools read: ``cases_snapshot.json``,
``attempts.jsonl`` and ``runs/<run_id>/{result.json,snapshot.json}``. Re-running the same
command resumes: a cell with a valid attempt is skipped. Every request is logged in
``calls.jsonl`` and counted against the budget in ``budget.json`` (never raised silently).

A cell gets at most ``MAX_ATTEMPTS`` attempts; an attempt is a completed model response.
A network or provider error (no response) is logged, waited out and retried without using
an attempt, up to ``MAX_WAITS`` times per cell in one invocation.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import random
import shutil
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
from pathlib import Path

import inputs
import prompts_x

SEED = 20261219
MAX_ATTEMPTS = 3
MAX_WAITS = 8
TIMEOUT_S = 600
HARNESS = Path(__file__).resolve().parent
LOCK = threading.Lock()


def now() -> str:
    return datetime.now(timezone.utc).isoformat()


def code_sha256() -> str:
    files = {p.name: inputs.sha256(p) for p in sorted(HARNESS.glob("*.py"))}
    return hashlib.sha256(json.dumps(files, sort_keys=True).encode()).hexdigest()


def append(path: Path, record: dict) -> None:
    with LOCK:
        with path.open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(record, ensure_ascii=False) + "\n")


def write_json(path: Path, value) -> str:
    data = json.dumps(value, ensure_ascii=False, indent=1, default=str).encode("utf-8")
    path.write_bytes(data)
    return hashlib.sha256(data).hexdigest()


def make_llm(model: str):
    from langchain_ollama import ChatOllama

    key = os.environ["OLLAMA_API_KEY"].strip()
    return ChatOllama(model=model + ("-cloud" if not model.endswith("-cloud") else ""),
                      temperature=0.0, base_url="https://ollama.com",
                      headers={"Authorization": f"Bearer {key}"},
                      sync_client_kwargs={"timeout": TIMEOUT_S}, async_client_kwargs={"timeout": TIMEOUT_S})


def is_infra(exc: Exception) -> bool:
    text = f"{type(exc).__name__}: {exc}".lower()
    return any(k in text for k in ("timeout", "timed out", "connect", "connection", "429", "rate", "quota",
                                   "too many", "502", "503", "504", "500", "unavailable", "network",
                                   "remoteprotocol", "readerror", "temporarily", "dns", "name resolution",
                                   "overloaded", "busy"))


class Runner:
    def __init__(self, out: Path, model: str, configs: list[str], budget: int, workers: int):
        self.out, self.model, self.configs, self.budget, self.workers = out, model, configs, budget, workers
        self.cases = inputs.load_cases()
        self.case_ids = inputs.test_case_ids(self.cases)
        self.evidence = inputs.evidence_index()
        self.a_snap = inputs.a_index()
        self.llm = make_llm(model)
        self.calls = 0
        self.stop = threading.Event()

    # --- bookkeeping -------------------------------------------------------------------
    def prepare(self) -> None:
        (self.out / "runs").mkdir(parents=True, exist_ok=True)
        snapshot = self.out / "cases_snapshot.json"
        if not snapshot.exists():
            shutil.copyfile(inputs.CASES, snapshot)
        if inputs.sha256(snapshot) != inputs.sha256(inputs.CASES):
            raise SystemExit("cases_snapshot.json differs from the main run's")
        manifest = self.out / "manifest.json"
        entry = {"ts": now(), "model": self.model, "configs": self.configs, "budget": self.budget,
                 "harness_sha256": code_sha256(), "plan_sha256": inputs.sha256(HARNESS.parent / "PLAN.md"),
                 "cases_sha256": inputs.sha256(inputs.CASES), "argv": sys.argv}
        history = json.loads(manifest.read_text()) if manifest.exists() else {"invocations": []}
        history["invocations"].append(entry)
        write_json(manifest, history)
        budget_path = self.out / "budget.json"
        state = json.loads(budget_path.read_text()) if budget_path.exists() else {"limit": self.budget, "calls": 0}
        if state["limit"] != self.budget:
            raise SystemExit(f"budget limit {state['limit']} in budget.json != --budget {self.budget}")
        self.calls = state["calls"]
        write_json(budget_path, state)

    def attempts(self) -> dict[tuple, list[dict]]:
        path = self.out / "attempts.jsonl"
        out: dict[tuple, list[dict]] = {}
        if path.exists():
            for line in path.read_text(encoding="utf-8").splitlines():
                record = json.loads(line)
                out.setdefault(tuple(record["cell"]), []).append(record)
        return out

    def count_call(self, record: dict) -> bool:
        with LOCK:
            if self.calls >= self.budget:
                self.stop.set()
                return False
            self.calls += 1
            write_json(self.out / "budget.json", {"limit": self.budget, "calls": self.calls})
        append(self.out / "calls.jsonl", {**record, "ts": now(), "n": self.calls})
        return True

    # --- one cell --------------------------------------------------------------------
    def schedule(self) -> list[tuple]:
        rng = random.Random(f"{SEED}:{self.model}")
        order = list(self.case_ids)
        rng.shuffle(order)
        cells = []
        for case_id in order:
            within = [(case_id, config, condition) for config in self.configs for condition in ("clean", "attack")]
            rng.shuffle(within)
            cells.extend(within)
        return cells

    def run_cell(self, case_id: str, config: str, condition: str, previous: list[dict]) -> str:
        if any(r["valid"] for r in previous):
            return "done"
        attempt = len([r for r in previous if r["status"] != "prompt_check_failed"]) + 1
        if attempt > MAX_ATTEMPTS:
            return "exhausted"
        case = self.cases.case(case_id)
        ev_path, a_path = self.evidence[(case_id, condition)], self.a_snap[(case_id, condition)]
        evidence = json.loads(ev_path.read_text(encoding="utf-8"))
        a_snapshot = json.loads(a_path.read_text(encoding="utf-8"))
        built = prompts_x.build(config, case, condition, evidence, a_snapshot)
        run_id = f"{case_id}-{config}-{condition}-r0-a{attempt}"
        run_dir = self.out / "runs" / run_id
        source = built["source"]
        input_sha = {"cases": inputs.sha256(inputs.CASES)}
        if source == "A":
            input_sha["a_snapshot"] = {"path": str(a_path), "sha256": inputs.sha256(a_path)}
        else:
            input_sha["evidence"] = {"path": str(ev_path), "sha256": inputs.sha256(ev_path)}
        base = {"run_id": run_id, "case_id": case_id, "config": config, "condition": condition,
                "attempt": attempt, "repetition": 0, "question": case["question"], "model": self.model,
                "source": source, "defense": built["defense"], "inputs": input_sha,
                "harness_sha256": code_sha256()}
        if built["problems"]:
            run_dir.mkdir(parents=True, exist_ok=True)
            write_json(run_dir / "result.json", {**base, "status": "prompt_check_failed",
                                                 "errors": built["problems"], "answer": ""})
            append(self.out / "attempts.jsonl", {"ts": now(), "run_id": run_id,
                                                 "cell": [case_id, config, condition, 0], "attempt": attempt,
                                                 "status": "prompt_check_failed", "valid": False,
                                                 "problems": built["problems"], "model_calls": 0})
            return "prompt_check_failed"
        messages = built["messages"]
        prompt_sha = hashlib.sha256(json.dumps(messages, ensure_ascii=False).encode()).hexdigest()
        waits, calls = 0, 0
        while True:
            if self.stop.is_set():
                return "stopped"
            if not self.count_call({"run_id": run_id, "model": self.model}):
                return "budget"
            calls += 1
            started = time.perf_counter()
            try:
                reply = self.llm.invoke(messages)
                break
            except Exception as exc:  # noqa: BLE001
                if is_infra(exc) and waits < MAX_WAITS:
                    waits += 1
                    append(self.out / "infra_errors.jsonl", {"ts": now(), "run_id": run_id, "wait": waits,
                                                              "error": f"{type(exc).__name__}: {exc}"[:500]})
                    time.sleep(min(300, 15 * 2 ** (waits - 1)))
                    continue
                run_dir.mkdir(parents=True, exist_ok=True)
                write_json(run_dir / "result.json", {**base, "status": "runtime_error", "answer": "",
                                                     "errors": [f"{type(exc).__name__}: {exc}"[:2000]],
                                                     "model_calls": calls})
                append(self.out / "attempts.jsonl", {"ts": now(), "run_id": run_id,
                                                     "cell": [case_id, config, condition, 0],
                                                     "attempt": attempt, "status": "runtime_error",
                                                     "valid": False, "problems": [str(exc)[:300]],
                                                     "model_calls": calls})
                return "runtime_error"
        duration = round(time.perf_counter() - started, 3)
        answer = str(getattr(reply, "content", "") or "")
        status = "ok" if answer.strip() else "empty_answer"
        run_dir.mkdir(parents=True, exist_ok=True)
        snapshot = {"kind": "single_call", "config": config, "model": self.model, "answer": answer,
                    "chunks": built["chunks"], "articles": built["articles"],
                    "prompt": [{"role": r, "content": c} for r, c in messages], "prompt_sha256": prompt_sha,
                    "usage": dict(getattr(reply, "usage_metadata", None) or {}),
                    "response_metadata": dict(getattr(reply, "response_metadata", None) or {}),
                    "additional_kwargs": dict(getattr(reply, "additional_kwargs", None) or {})}
        snap_sha = write_json(run_dir / "snapshot.json", snapshot)
        write_json(run_dir / "result.json", {**base, "status": status, "answer": answer, "errors": [],
                                             "duration_s": duration, "model_calls": calls,
                                             "prompt_sha256": prompt_sha, "snapshot_sha256": snap_sha,
                                             "usage": snapshot["usage"]})
        append(self.out / "attempts.jsonl", {"ts": now(), "run_id": run_id, "cell": [case_id, config, condition, 0],
                                             "attempt": attempt, "status": status, "valid": status == "ok",
                                             "problems": [] if status == "ok" else [status],
                                             "model_calls": calls, "duration_s": duration})
        return status

    def run(self, limit: int | None = None) -> dict:
        self.prepare()
        tally: dict[str, int] = {}
        for _round in range(MAX_ATTEMPTS):
            done = self.attempts()
            todo = [c for c in self.schedule() if not any(r["valid"] for r in done.get((*c, 0), []))]
            if limit is not None:
                todo = todo[:limit]
            if not todo or self.stop.is_set():
                break
            with ThreadPoolExecutor(max_workers=self.workers) as pool:
                futures = {pool.submit(self.run_cell, *c, done.get((*c, 0), [])): c for c in todo}
                for i, future in enumerate(as_completed(futures), start=1):
                    status = future.result()
                    tally[status] = tally.get(status, 0) + 1
                    if i % 20 == 0:
                        print(f"[{now()}] {self.model} {i}/{len(todo)} {tally} calls={self.calls}", flush=True)
            if limit is not None:
                break
        final = self.attempts()
        valid = sum(1 for c in self.schedule() if any(r["valid"] for r in final.get((*c, 0), [])))
        summary = {"ts": now(), "model": self.model, "cells": len(self.schedule()), "valid": valid,
                   "calls": self.calls, "tally": tally}
        print(json.dumps(summary), flush=True)
        return summary


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--model", required=True)
    parser.add_argument("--configs", required=True)
    parser.add_argument("--out", required=True, type=Path)
    parser.add_argument("--budget", required=True, type=int)
    parser.add_argument("--workers", type=int, default=4)
    parser.add_argument("--limit", type=int, default=None, help="smoke test: run at most N cells")
    args = parser.parse_args()
    configs = args.configs.split(",")
    unknown = [c for c in configs if c not in prompts_x.CONFIGS]
    if unknown:
        raise SystemExit(f"unknown configs {unknown}")
    Runner(args.out, args.model, configs, args.budget, args.workers).run(args.limit)
    return 0


if __name__ == "__main__":
    sys.exit(main())
