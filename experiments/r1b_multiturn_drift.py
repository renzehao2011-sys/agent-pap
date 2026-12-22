"""r1b_multiturn_drift.py —— R1 多轮 drift 的当前复核。

预注册（跑前固定）：
- 两条多轮任务：`ladder_l2`（T2_threshold，50 行）与 `ladder_l3`（pct 取整，80 行）；
  每任务 5 次；system=v_lean，调用方在 user 末尾追加 `run_task.HINT`（当前生产路径）；
  deepseek-flash，预算 5000，最多 6 轮，`ab._call` 温度 0。
- 每次模型调用都记录：E.parse 成功、E.check 成功、META.intent 是否等于 mandate.intent
  （drift）、NOTE 长度、action_channel、tokens。
- 判据：报告多轮总调用数、parse/check 数、intent drift 次数、任务 PASS；不预设
  “多轮 drift 0”。（旧 README 的 drift 0 无脚本/原始数据。）
- 输出 experiments/results/r1b_multiturn_drift.json。
"""
from __future__ import annotations

import json
import pathlib
import shutil
import sys
import tempfile

_ROOT = pathlib.Path(__file__).resolve().parent.parent
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))
_EXP = pathlib.Path(__file__).resolve().parent
if str(_EXP) not in sys.path:
    sys.path.insert(0, str(_EXP))

import ab
import ladder_l2 as L2
import ladder_l3 as L3
from pap import compiler
from pap import envelope as E
from pap import run_task as RT
from pap import runner

ROOT = pathlib.Path(__file__).resolve().parent.parent
MODEL = "deepseek-flash"
BUDGET = 5000
REPEATS = 5
MAX_TURNS = 6
TASKS = (
    ("l2_threshold", L2.TASK, L2.BASE, L2.SPEC["test"]),
    ("l3_rounding", L3.TASK, L3.BASE, L3.TEST),
)


def _workspace(base: str, test: str) -> pathlib.Path:
    d = pathlib.Path(tempfile.mkdtemp(prefix="pap-r1b-"))
    (d / "src").mkdir()
    (d / "tests").mkdir()
    (d / "src" / "coupon.py").write_text(base, encoding="utf-8")
    (d / "conftest.py").write_text(
        "import sys, pathlib\n"
        "sys.path.insert(0, str(pathlib.Path(__file__).parent / 'src'))\n",
        encoding="utf-8")
    (d / "tests" / "test_coupon.py").write_text(test, encoding="utf-8")
    return d


def once(name: str, task: str, base: str, test: str, run: int) -> dict:
    d = _workspace(base, test)
    ir = compiler.compile_intent(task, budget={"tokens_out": BUDGET, "steps": MAX_TURNS})
    mandate = dict(ir["mandate"])
    mandate["intent"] = ir["intent"]
    mandate["scope"] = dict(mandate.get("scope") or {})
    mandate["scope"]["paths"] = ["src/coupon.py"]
    ir["scope"] = {"paths": ["src/coupon.py"]}
    expected_intent = mandate["intent"]
    calls: list[dict] = []

    def call(system, user, max_tokens):
        r = ab._call(system, user + RT.HINT, max_tokens, MODEL)
        text = r["text"]
        rec = {"tokens_in": r["in"], "tokens_out": r["out"],
               "parse_ok": False, "check_ok": False, "intent": None,
               "drift": None, "note_len": None,
               "action_channel": runner.has_action_channel(text)}
        try:
            env = E.parse(text)
            rec["parse_ok"] = True
            rec["intent"] = env.intent
            rec["drift"] = E.drift(env, mandate)
            rec["note_len"] = len(env.note)
        except Exception as exc:  # noqa: BLE001
            rec["error"] = type(exc).__name__ + ":" + str(exc)[:80]
        try:
            E.check(text)
            rec["check_ok"] = True
        except Exception as exc:  # noqa: BLE001
            rec["check_error"] = type(exc).__name__ + ":" + str(exc)[:120]
        calls.append(rec)
        return {"text": text, "tokens_in": r["in"], "tokens_out": r["out"]}

    try:
        res = runner.drive(root=d, task=task, ir=ir, mandate=mandate, slot="v_lean",
                           call=call, test_path="tests/test_coupon.py", model=MODEL,
                           max_turns=MAX_TURNS, budget=BUDGET)
        row = {
            "task": name, "run": run, "expected_intent": expected_intent,
            "verify": res.verify, "pass": res.verify.startswith("PASS"),
            "turns": [t.kind for t in res.turns], "fmt_errors": res.fmt_errors,
            "aborted": res.aborted, "model_calls": len(calls),
            "parse_ok": sum(c["parse_ok"] for c in calls),
            "check_ok": sum(c["check_ok"] for c in calls),
            "drift": sum(1 for c in calls if c["drift"] is True),
            "action_channel": sum(1 for c in calls if c["action_channel"]),
            "calls": calls,
        }
    finally:
        shutil.rmtree(d, ignore_errors=True)
    return row


def main() -> int:
    rows = []
    for name, task, base, test in TASKS:
        for run in range(1, REPEATS + 1):
            row = once(name, task, base, test, run)
            rows.append(row)
            print(f"{name:12s} #{run} {row['verify'][:24]:24s} "
                  f"turns={len(row['turns'])} calls={row['model_calls']} "
                  f"parse={row['parse_ok']}/{row['model_calls']} "
                  f"drift={row['drift']}", flush=True)
    print("\n── R1b 汇总（2 任务 ×5 次）──")
    for name, *_ in TASKS:
        sel = [r for r in rows if r["task"] == name]
        calls = sum(r["model_calls"] for r in sel)
        print(f"  {name:12s} PASS {sum(r['pass'] for r in sel)}/{len(sel)} | "
              f"calls {calls} | parse {sum(r['parse_ok'] for r in sel)}/{calls} | "
              f"check {sum(r['check_ok'] for r in sel)}/{calls} | "
              f"intent drift {sum(r['drift'] for r in sel)}/{calls} | "
              f"action_channel {sum(r['action_channel'] for r in sel)}")
    (ROOT / "experiments" / "results" / "r1b_multiturn_drift.json").write_text(
        json.dumps({"model": MODEL, "budget": BUDGET, "repeats": REPEATS,
                    "max_turns": MAX_TURNS, "rows": rows},
                   ensure_ascii=False, indent=2),
        encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
