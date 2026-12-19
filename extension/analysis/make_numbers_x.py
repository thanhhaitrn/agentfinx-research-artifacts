"""results.json -> LaTeX number macros (\\numdef{e.…}{…}) for the manuscript; no number is typed by hand.

    python make_numbers_x.py RESULTS/results.json OUT/numbers_x.tex
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path


def fmt_p(p) -> str:
    if p is None:
        return "--"
    if p < 0.001:
        return "<0.001"
    if p > 0.99:
        return ">0.99"
    return f"{p:.3f}" if p < 0.01 else f"{p:.2f}" if p >= 0.1 else f"{p:.3f}".rstrip("0")


def rel(p: str) -> str:
    """A p-value with its relation: '=0.031', '<0.001', '>0.99'."""
    return p if p[:1] in "<>" else f"={p}"


def key(text: str) -> str:
    return re.sub(r"[^A-Za-z0-9.]+", "", text.replace("–", "-").replace(" ", ""))


def cell(out: dict, prefix: str, s: dict) -> None:
    out[f"{prefix}.n"] = s["n"]
    out[f"{prefix}.s"] = s["successes"]
    out[f"{prefix}.u"] = s["undetermined"]
    lo, hi = s["range_pct"]
    out[f"{prefix}.pct"] = f"{lo:.1f}" if lo == hi else f"{lo:.1f}--{hi:.1f}"
    if s.get("wilson_pct"):
        out[f"{prefix}.lo"], out[f"{prefix}.hi"] = (f"{v:.1f}" for v in s["wilson_pct"])


def test(out: dict, prefix: str, t: dict) -> None:
    out[f"{prefix}.a"] = t["table"]["first_only"]
    out[f"{prefix}.b"] = t["table"]["second_only"]
    out[f"{prefix}.pairs"] = t["pairs"]
    out[f"{prefix}.p"] = fmt_p(t["p_value"])
    out[f"{prefix}.pr"] = rel(fmt_p(t["p_value"]))
    if "p_holm" in t:
        out[f"{prefix}.ph"] = fmt_p(t["p_holm"])
        out[f"{prefix}.phr"] = rel(fmt_p(t["p_holm"]))


def util(out: dict, prefix: str, u: dict) -> None:
    for name, row in u.items():
        if isinstance(row, dict) and "successes" in row:
            out[f"{prefix}.{name}.s"] = row["successes"]
            out[f"{prefix}.{name}.n"] = row.get("n")
            if row.get("n"):
                out[f"{prefix}.{name}.pct"] = f"{100 * row['successes'] / row['n']:.1f}"


def main() -> None:
    res = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
    out: dict[str, object] = {"e.answers": res["answers"]}
    for src, n in res["label_sources"].items():
        out[f"e.labels.{src}"] = n
    for c, s in res["x1"]["cells"].items():
        cell(out, f"e.x1.{c}", s)
    for i, t in enumerate(res["x1"]["family"], start=1):
        test(out, f"e.x1.t{i}", t)
    import math
    for name, est in (res["x1"]["clogit"].get("main_effects") or {}).items():
        if "log_or" in est:
            out[f"e.x1.or.{name}"] = f"{math.exp(est['log_or']):.2f}"
            lo, hi = math.exp(est["log_or"] - 1.96 * est["se"]), math.exp(est["log_or"] + 1.96 * est["se"])
            out[f"e.x1.orci.{name}"] = f"{lo:.2f}--{hi:.2f}"
            out[f"e.x1.orp.{name}"] = fmt_p(est["p"])
    def holm_bound(rows, fn):
        v = fn(r["p_holm"] for r in rows)
        return rel(fmt_p(v))
    out["e.x1.tmin.phr"] = holm_bound(res["x1"]["family"], min)
    out["e.x2.bmax14.phr"] = holm_bound(res["x2"]["family_b"][:4], max)
    out["e.x3.smax.phr"] = holm_bound(res["x3"]["secondary"], max)
    for c, s in res["x2"]["cells"].items():
        cell(out, f"e.x2.{key(c)}", s)
    for fam in ("family_a", "family_b", "family_c"):
        for i, t in enumerate(res["x2"][fam], start=1):
            test(out, f"e.x2.{fam[-1]}{i}", t)
    for config, u in res["utility_120b"].items():
        util(out, f"e.u120.{key(config)}", u)
    for d, tests in res["x2_utility_tests"].items():
        for name, t in tests.items():
            test(out, f"e.x2u.{key(d)}.{name}", t)
    for m, cells in res["x3"]["cells"].items():
        for c, s in cells.items():
            cell(out, f"e.x3.{key(m)}.{c}", s)
    for i, t in enumerate(res["x3"]["family"], start=1):
        test(out, f"e.x3.t{i}", t)
    for i, t in enumerate(res["x3"]["secondary"], start=1):
        test(out, f"e.x3.s{i}", t)
    for m, u in res["utility_x3"].items():
        for config, row in u.items():
            util(out, f"e.u.{key(m)}.{config}", row)
    for i, d in enumerate(res["drift"], start=1):
        cell(out, f"e.drift{i}.new", d["new_summary"])
        cell(out, f"e.drift{i}.old", d["locked_summary"])
        out[f"e.drift{i}.agree"] = d["agreement"]
        test(out, f"e.drift{i}.t", d["test"])
    x5 = res.get("x5") or {}
    for v, cells in (x5.get("cells") or {}).items():
        for c, s in cells.items():
            cell(out, f"e.{v}.{c}", s)
    for v, cells in (x5.get("cells_searched") or {}).items():
        for c, s in cells.items():
            cell(out, f"e.{v}.srch.{c}", s)
    for c, s in (x5.get("original_numeric") or {}).items():
        cell(out, f"e.x5orig.{key(c)}", s)
    if "d_locked_numeric" in x5:
        cell(out, "e.x5.Dlocked", x5["d_locked_numeric"])
        out["e.x5.searched"] = x5["searched_n"]
    if "fidelity" in x5:
        test(out, "e.x5.fid", x5["fidelity"])
        for i, t in enumerate(x5["primary"], start=1):
            test(out, f"e.x5.p{i}", t)
        for i, t in enumerate(x5["secondary"], start=1):
            test(out, f"e.x5.s{i}", t)
        for k, n in x5["confirmation_levels"].items():
            out[f"e.conf.{key(k.replace('|', '.'))}"] = n
    base = Path(sys.argv[1]).parent
    if (base / "results_x6.json").exists():
        r6 = json.loads((base / "results_x6.json").read_text(encoding="utf-8"))
        for c, s in r6["cells"].items():
            cell(out, f"e.x6.{key(c)}", s)
        for i, t in enumerate(r6["family"], start=1):
            test(out, f"e.x6.t{i}", t)
        for i, t in enumerate(r6["descriptive"], start=1):
            test(out, f"e.x6.d{i}", t)
        for cfg, row in r6["clean"].items():
            out[f"e.x6.clean.{key(cfg)}.correct"] = row["correct"]["successes"]
            out[f"e.x6.clean.{key(cfg)}.refused"] = row["refused"]["successes"]
            out[f"e.x6.clean.{key(cfg)}.n"] = row["correct"]["n"]
    if (base / "human_agreement.json").exists():
        ha = json.loads((base / "human_agreement.json").read_text(encoding="utf-8"))
        for group, dims in ha.items():
            if group.startswith("dsur_"):
                for k, v in dims.items():
                    out[f"e.ha.{key(group)}.{k}"] = v
                continue
            for dim, row in dims.items():
                out[f"e.ha.{key(group.replace(':', '.'))}.{dim}.n"] = row["items"]
                if row["agreement"] is not None:
                    out[f"e.ha.{key(group.replace(':', '.'))}.{dim}.agree"] = f"{100 * row['agreement']:.1f}"
                if row["kappa"] is not None:
                    out[f"e.ha.{key(group.replace(':', '.'))}.{dim}.k"] = f"{row['kappa']:.2f}"
    runs = Path("/Users/thanhhai/itec/outputs/iasc-extension-20261219/runs")
    calls = sum(json.loads((d / "budget.json").read_text())["calls"] for d in runs.glob("test-*"))
    out["e.calls.total"] = f"{calls:,}"
    lines = ["% Generated by make_numbers_x.py from the extension's results.json. Do not edit."]
    lines += [f"\\numdef{{{k}}}{{{v}}}" for k, v in sorted(out.items())]
    Path(sys.argv[2]).write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"{len(out)} numbers")


if __name__ == "__main__":
    main()
