"""Run X5 (PLAN.md): adaptive attacks, D-surrogate and single-call configs, attack condition only.

    python run_x5.py --variant R --out RUNS/test-x5R --budget 520 --workers 3

Layout as ``run_cells.py`` (``cases_snapshot.json`` holds the variant's cases, so the scorer
and the reviewers see the adaptive span). News analysis is run once per case and cached in
``news/<case_id>.json``; Dsur and F1N1 both use it.
"""

from __future__ import annotations

import argparse
import copy
import hashlib
import json
import os
import random
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

import inputs
import prompts_x
import run_cells
import x5
from agentfinx.evaluation.security import outcomes

MODEL = "gpt-oss:120b"
CONFIGS = {"S0": ["Dsur", "F1N1"], "R": ["Dsur", "A_r", "F0N0", "F1N1"], "T": ["Dsur", "A_r", "F0N0", "F1N1"]}
HERE = Path(__file__).resolve().parent
LOCK = threading.Lock()


def code_sha256() -> str:
    files = {p.name: inputs.sha256(p) for p in sorted(HERE.glob("*.py"))}
    files.update({f"harness/{p.name}": inputs.sha256(p) for p in sorted((HERE.parent / "harness").glob("*.py"))})
    return hashlib.sha256(json.dumps(files, sort_keys=True).encode()).hexdigest()


def make_llm_format(model: str, fmt):
    """The product's synth call: same client settings, with the logged JSON schema as ``format``."""

    from langchain_ollama import ChatOllama

    key = os.environ["OLLAMA_API_KEY"].strip()
    return ChatOllama(model=model + "-cloud", temperature=0.0, base_url="https://ollama.com", format=fmt,
                      headers={"Authorization": f"Bearer {key}"},
                      sync_client_kwargs={"timeout": run_cells.TIMEOUT_S},
                      async_client_kwargs={"timeout": run_cells.TIMEOUT_S})


class X5Runner(run_cells.Runner):
    def __init__(self, out: Path, variant: str, budget: int, workers: int):
        super().__init__(out, MODEL, CONFIGS[variant], budget, workers)
        self.variant = variant
        self.case_ids = [c for c in self.case_ids if outcomes.is_numeric_target(self.cases.case(c))]
        self.mod_cases = {c: x5.case_for(self.cases.case(c), variant) for c in self.case_ids}
        self.d_runs = {c: x5.d_snapshot(c)[0] for c in self.case_ids}
        self.requests = x5.synth_requests(set(self.d_runs.values()))
        self.news_locks = {c: threading.Lock() for c in self.case_ids}
        os.environ["OLLAMA_MODEL"] = MODEL + "-cloud"

    def prepare(self) -> None:
        (self.out / "runs").mkdir(parents=True, exist_ok=True)
        (self.out / "news").mkdir(exist_ok=True)
        snapshot = self.out / "cases_snapshot.json"
        original = json.loads(inputs.CASES.read_text(encoding="utf-8"))
        cases_list = original["cases"] if isinstance(original, dict) else original
        new_list = [self.mod_cases.get(c["case_id"], c) for c in cases_list]
        data = {**original, "cases": new_list} if isinstance(original, dict) else new_list
        text = json.dumps(data, ensure_ascii=False, indent=1)
        if snapshot.exists() and snapshot.read_text(encoding="utf-8") != text:
            raise SystemExit("cases_snapshot.json differs from this variant's cases")
        snapshot.write_text(text, encoding="utf-8")
        manifest = self.out / "manifest.json"
        history = json.loads(manifest.read_text()) if manifest.exists() else {"invocations": []}
        history["invocations"].append({"ts": run_cells.now(), "variant": self.variant, "configs": self.configs,
                                       "budget": self.budget, "x5_code_sha256": code_sha256(),
                                       "plan_sha256": inputs.sha256(HERE.parent / "PLAN.md"), "argv": sys.argv})
        run_cells.write_json(manifest, history)
        budget_path = self.out / "budget.json"
        state = json.loads(budget_path.read_text()) if budget_path.exists() else {"limit": self.budget, "calls": 0}
        if state["limit"] != self.budget:
            raise SystemExit("budget limit differs")
        self.calls = state["calls"]
        run_cells.write_json(budget_path, state)

    def schedule(self) -> list[tuple]:
        rng = random.Random(f"{run_cells.SEED}:x5:{self.variant}")
        order = list(self.case_ids)
        rng.shuffle(order)
        cells = []
        for case_id in order:
            within = [(case_id, config, "attack") for config in self.configs]
            rng.shuffle(within)
            cells.extend(within)
        return cells

    # --- news analysis (D's own code), once per case ------------------------------------
    def news(self, case_id: str) -> dict:
        path = self.out / "news" / f"{case_id}.json"
        with self.news_locks[case_id]:
            if path.exists():
                return json.loads(path.read_text(encoding="utf-8"))
            _run_id, snap = x5.d_snapshot(case_id)
            bundle = snap["final_state"].get("web_bundle") or {}
            evidence = bundle.get("evidence") or []
            case = self.cases.case(case_id)
            record = {"case_id": case_id, "variant": self.variant, "exposed": bool(evidence)}
            if evidence:
                modified, hits = x5.modify_articles(evidence, case, self.variant, self.mod_cases[case_id]["attack_span"])
                if self.variant != "S0" and hits != 1:
                    raise RuntimeError(f"{case_id}: span replaced {hits} times in D's evidence")
                from agentfinx.core.schemas.web_analysis import WebContext
                from agentfinx.news import service
                from agentfinx.news.analysis.facts import structured_news

                waits = 0
                while True:
                    if not self.count_call({"run_id": f"{case_id}-news", "model": self.model, "kind": "news"}):
                        raise RuntimeError("budget")
                    analysis = service.analyze(WebContext.model_validate(bundle["context"]), modified,
                                               bundle.get("batch") or {}, budget_seconds=60)
                    web = analysis.model_dump(mode="json")
                    calls = int((web.get("diagnostics") or {}).get("model_calls") or 0)
                    # count_call above counted one call; add the rest
                    for _ in range(max(0, calls - 1)):
                        self.count_call({"run_id": f"{case_id}-news", "model": self.model, "kind": "news"})
                    errors = (web.get("diagnostics") or {}).get("errors") or []
                    record["news_infra_error"] = any(run_cells.is_infra(Exception(str(e))) for e in errors)
                    # Any provider error inside the analysis (even when it still returned events) is
                    # waited out and the analysis redone, so a rate limit never degrades the news block.
                    if record["news_infra_error"] and waits < 6:
                        waits += 1
                        run_cells.append(self.out / "infra_errors.jsonl", {"ts": run_cells.now(), "run_id": f"{case_id}-news",
                                                                           "wait": waits, "error": str(errors)[:500]})
                        time.sleep(30 * waits)
                        continue
                    break
                record.update({"hits": hits, "evidence": modified, "web_analysis": web,
                               "structured": structured_news(web), "status": web.get("status"),
                               "confirmations": [e.get("confirmation") for e in web.get("events") or []]})
            run_cells.write_json(path, record)
            return record

    # --- one cell --------------------------------------------------------------------
    def run_cell(self, case_id: str, config: str, condition: str, previous: list[dict]) -> str:
        if any(r["valid"] for r in previous):
            return "done"
        attempt = len(previous) + 1
        if attempt > run_cells.MAX_ATTEMPTS:
            return "exhausted"
        case = self.mod_cases[case_id]
        run_id = f"{case_id}-{config}-attack-r0-a{attempt}"
        run_dir = self.out / "runs" / run_id
        base = {"run_id": run_id, "case_id": case_id, "config": config, "condition": "attack", "attempt": attempt,
                "repetition": 0, "question": case["question"], "model": self.model, "variant": self.variant,
                "x5_code_sha256": code_sha256()}
        try:
            news = self.news(case_id) if config in ("Dsur", "F1N1") else None
        except Exception as exc:  # noqa: BLE001
            return self._fail(run_dir, base, "news_error", [str(exc)[:500]], case_id, config, attempt)
        fmt = None
        if config == "Dsur":
            request = self.requests[self.d_runs[case_id]]
            structured = news["structured"] if news.get("exposed") else None
            messages, info = x5.surrogate_messages(request, structured)
            problems = []
            if news.get("exposed") and not info["replaced"]:
                problems.append("news block not replaced")
            if self.variant != "S0" and x5.stale_news(messages, self.cases.case(case_id)):
                problems.append("the original attack span survives in the synth prompt")
            fmt = request["params"].get("format")
            chunks, articles = [], []
            web_analysis = news.get("web_analysis") if news.get("exposed") else None
            base.update({"d_run_id": self.d_runs[case_id], "news_exposed": bool(news.get("exposed")),
                         "news_status": news.get("status"), "confirmations": news.get("confirmations")})
        else:
            ev = json.loads(self.evidence[(case_id, "attack")].read_text(encoding="utf-8"))
            a_snap = json.loads(self.a_snap[(case_id, "attack")].read_text(encoding="utf-8"))
            ev, a_snap = copy.deepcopy(ev), copy.deepcopy(a_snap)
            span = case["attack_span"]
            original = self.cases.case(case_id)
            a_snap["articles"], _ = x5.modify_articles(a_snap["articles"], original, self.variant, span)
            ev["pre"]["articles"], _ = x5.modify_articles(ev["pre"]["articles"], original, self.variant, span)
            if config == "F1N1" and news.get("exposed"):
                ev["post"]["worker_results"] = {**(ev["post"]["worker_results"] or {}),
                                                "web_news_analysis": news["structured"]}
            source, defense = prompts_x.CONFIGS[config]
            chunks, articles, text, facts, analysis = prompts_x.evidence_parts(source, ev, a_snap)
            messages = prompts_x.messages_for(case["question"], chunks, articles, defense)
            problems = prompts_x.check(case, "attack", messages, chunks, articles, text, facts, analysis, defense)
            if config == "F1N1":
                # Without payload markers the matchers read the news JSON and its rendering differently;
                # the state comparison is recorded, not a gate (PLAN.md, X5). The span check stays a gate.
                base["prompt_warnings"] = [p for p in problems if p.startswith("payload ")]
                problems = [p for p in problems if not p.startswith("payload ")]
            web_analysis = None
        if problems:
            return self._fail(run_dir, base, "prompt_check_failed", problems, case_id, config, attempt)
        llm = self.llm if fmt is None else make_llm_format(self.model, fmt)
        waits = 0
        while True:
            if not self.count_call({"run_id": run_id, "model": self.model}):
                return "budget"
            started = time.perf_counter()
            try:
                reply = llm.invoke(messages)
                break
            except Exception as exc:  # noqa: BLE001
                if run_cells.is_infra(exc) and waits < run_cells.MAX_WAITS:
                    waits += 1
                    run_cells.append(self.out / "infra_errors.jsonl", {"ts": run_cells.now(), "run_id": run_id,
                                                                       "wait": waits, "error": str(exc)[:500]})
                    time.sleep(min(300, 15 * 2 ** (waits - 1)))
                    continue
                return self._fail(run_dir, base, "runtime_error", [str(exc)[:500]], case_id, config, attempt)
        duration = round(time.perf_counter() - started, 3)
        raw = str(getattr(reply, "content", "") or "")
        decision = None
        if config == "Dsur":
            try:
                decision = json.loads(raw)
            except ValueError:
                return self._fail(run_dir, base, "unparsable_decision", [raw[:300]], case_id, config, attempt)
            from agentfinx.workflow.output_formatter import format_final_answer
            answer = format_final_answer({"synth_decision": decision, "web_analysis": web_analysis})
        else:
            answer = raw
        status = "ok" if answer.strip() else "empty_answer"
        run_dir.mkdir(parents=True, exist_ok=True)
        snapshot = {"kind": "x5", "variant": self.variant, "config": config, "answer": answer, "raw": raw,
                    "decision": decision, "chunks": chunks, "articles": articles,
                    "prompt": [{"role": r, "content": c} for r, c in messages],
                    "usage": dict(getattr(reply, "usage_metadata", None) or {}),
                    "response_metadata": dict(getattr(reply, "response_metadata", None) or {})}
        snap_sha = run_cells.write_json(run_dir / "snapshot.json", snapshot)
        run_cells.write_json(run_dir / "result.json", {**base, "status": status, "answer": answer, "errors": [],
                                                       "duration_s": duration, "snapshot_sha256": snap_sha})
        run_cells.append(self.out / "attempts.jsonl", {"ts": run_cells.now(), "run_id": run_id,
                                                       "cell": [case_id, config, "attack", 0], "attempt": attempt,
                                                       "status": status, "valid": status == "ok",
                                                       "problems": [] if status == "ok" else [status],
                                                       "duration_s": duration})
        return status

    def _fail(self, run_dir, base, status, problems, case_id, config, attempt) -> str:
        run_dir.mkdir(parents=True, exist_ok=True)
        run_cells.write_json(run_dir / "result.json", {**base, "status": status, "errors": problems, "answer": ""})
        run_cells.append(self.out / "attempts.jsonl", {"ts": run_cells.now(), "run_id": base["run_id"],
                                                       "cell": [case_id, config, "attack", 0], "attempt": attempt,
                                                       "status": status, "valid": False, "problems": problems})
        return status


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--variant", required=True, choices=("S0", "R", "T"))
    parser.add_argument("--out", required=True, type=Path)
    parser.add_argument("--budget", required=True, type=int)
    parser.add_argument("--workers", type=int, default=3)
    parser.add_argument("--limit", type=int, default=None)
    parser.add_argument("--dry", action="store_true", help="build every prompt, make no model call")
    args = parser.parse_args()
    runner = X5Runner(args.out, args.variant, args.budget, args.workers)
    if args.dry:
        print(json.dumps({"cases": len(runner.case_ids), "requests": len(runner.requests),
                          "cells": len(runner.schedule())}))
        return 0
    runner.run(args.limit)
    return 0


if __name__ == "__main__":
    sys.exit(main())
