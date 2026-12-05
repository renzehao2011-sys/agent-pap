"""需要真模型的参数扫描：MAX_BAD_RETRY / guard_budget。

这两个参数只在「模型真的越界改代码」时才有意义，离线测不出来。

    PAP_API_KEY=... PAP_BASE_URL=... PAP_OFFLINE=0 \
        python3 experiments/param_sweep_model.py bad_retry 3
    ... param_sweep_model.py budget 3

判据：
- MAX_BAD_RETRY：调低会提前中止（保护成本），调高会多给机会（可能救回来）
- guard_budget：轮次预算，调低撞上限，调高浪费
"""
from __future__ import annotations

import json
import os
import pathlib
import shutil
import sys
import tempfile

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import importlib

from pap import executor  # noqa: E402
from pap import llm  # noqa: E402
from pap import runner  # noqa: E402

# 会触发 bad_source 的金标（任务含「参数」→ 签名变更检查触发）
CASE_BAD_RETRY = "g21_bigfile_tax"
# 不含「参数/签名」但可能触发越界改动的金标（guard_budget +2 生效）
CASE_BUDGET = "g12_round_half_up"


def _load(cid: str) -> dict:
    return json.loads((ROOT / "golden" / "cases" / f"{cid}.json").read_text(encoding="utf-8"))


def _run(case: dict, model: str, max_turns: int) -> dict:
    d = pathlib.Path(tempfile.mkdtemp(prefix="psm_"))
    try:
        for rel, body in case["base"].items():
            p = d / rel
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(body, encoding="utf-8")
        (d / "tests").mkdir()
        (d / "tests/test_case.py").write_text(case["test"], encoding="utf-8")
        (d / "conftest.py").write_text(
            "import sys, pathlib\n"
            "sys.path.insert(0, str(pathlib.Path(__file__).parent / 'src'))\n"
            "sys.path.insert(0, str(pathlib.Path(__file__).parent))\n", encoding="utf-8")

        paths = list(case["base"])
        ir = {"intent": "mutate", "scope": {"paths": paths}, "task": case["task"]}
        mandate = {"id": "mnt_ps", "intent": "mutate", "risk": "L1",
                   "ttl": 900, "scope": {"paths": paths}}
        res = runner.drive(
            root=d, task=case["task"], ir=ir, mandate=mandate, slot="v_project",
            call=lambda system, user, mt: llm.call(
                model, system.encode() if isinstance(system, str) else system, user, mt),
            test_path="tests/test_case.py", model=model, max_turns=max_turns)
        kinds = [t.kind for t in res.turns]
        return {"pass": bool(res.verify.startswith("PASS")),
                "verify": res.verify[:20], "turns": len(res.turns),
                "bad": kinds.count("bad_source_retry"),
                "aborted": res.aborted}
    finally:
        shutil.rmtree(d, ignore_errors=True)


def sweep_bad_retry(values, n, model) -> list[dict]:
    case = _load(CASE_BAD_RETRY)
    orig = runner.MAX_BAD_RETRY
    rows = []
    try:
        for v in values:
            runner.MAX_BAD_RETRY = v
            runs = [_run(case, model, max_turns=12) for _ in range(n)]
            ok = sum(1 for r in runs if r["pass"])
            rows.append({
                "MAX_BAD_RETRY": v,
                "PASS": f"{ok}/{n}",
                "平均轮次": round(sum(r["turns"] for r in runs) / n, 1),
                "平均bad": round(sum(r["bad"] for r in runs) / n, 1),
                "中止数": sum(1 for r in runs if r["aborted"]),
            })
            print(f"  MAX_BAD_RETRY={v}: {ok}/{n}", flush=True)
    finally:
        runner.MAX_BAD_RETRY = orig
    return rows


def sweep_budget(values, n, model) -> list[dict]:
    case = _load(CASE_BUDGET)
    rows = []
    for v in values:
        runs = []
        for _ in range(n):
            # guard_budget 是函数，直接打补丁
            orig = runner.guard_budget
            runner.guard_budget = lambda task, base=v, _o=orig: _o(task, base=v)
            try:
                runs.append(_run(case, model, max_turns=v))
            finally:
                runner.guard_budget = orig
        ok = sum(1 for r in runs if r["pass"])
        rows.append({
            "base": v,
            "PASS": f"{ok}/{n}",
            "平均轮次": round(sum(r["turns"] for r in runs) / n, 1),
            "撞上限": sum(1 for r in runs if r["turns"] >= v),
        })
        print(f"  guard_budget base={v}: {ok}/{n}", flush=True)
    return rows


def main(argv: list[str]) -> int:
    if llm.offline():
        print("需要真模型：export PAP_API_KEY=... PAP_OFFLINE=0")
        return 1
    what = argv[1] if len(argv) > 1 else "all"
    n = int(argv[2]) if len(argv) > 2 else 3
    model = os.environ.get("PAP_MODEL", "deepseek-flash")

    out = {}
    if what in ("bad_retry", "all"):
        print(f"\n=== MAX_BAD_RETRY（{CASE_BAD_RETRY}, {n} 次）")
        rows = sweep_bad_retry((1, 2, 3, 5, 8), n, model)
        out["bad_retry"] = rows
        print("\n" + "  ".join(f"{h:>14s}" for h in rows[0]))
        for r in rows:
            print("  ".join(f"{str(r[h]):>14s}" for h in rows[0]))

    if what in ("budget", "all"):
        print(f"\n=== guard_budget（{CASE_BUDGET}, {n} 次）")
        rows = sweep_budget((4, 5, 6, 8), n, model)
        out["budget"] = rows
        print("\n" + "  ".join(f"{h:>14s}" for h in rows[0]))
        for r in rows:
            print("  ".join(f"{str(r[h]):>14s}" for h in rows[0]))

    p = ROOT / "experiments" / "out" / "param_sweep_model.json"
    p.parent.mkdir(exist_ok=True)
    p.write_text(json.dumps({"model": model, "n": n, "result": out},
                            ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"\n结果：{p}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
