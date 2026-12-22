"""r4_probe_ceiling_recheck.py —— R4 v4-pro 可测性探针的当前复核。

预注册（跑前固定）：
- 模型 deepseek-v4-pro，T2 任务，预算 16000，B 与 ACCEPT 各 1 次（与旧探针同形）。
- 记录 finish / reasoning / out / code / pass / 耗时；任一 finish==length 则
  verdict=untestable，否则 testable（只回答“当前链路可不可测”，不推方向）。
- 输出 experiments/results/probe_ceiling_recheck.json，不覆盖旧 probe_ceiling.json。
"""
from __future__ import annotations

import json
import pathlib
import sys

_ROOT = pathlib.Path(__file__).resolve().parent.parent
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))
_EXP = pathlib.Path(__file__).resolve().parent
if str(_EXP) not in sys.path:
    sys.path.insert(0, str(_EXP))

import ab
import accept_probe as A
import granularity as G
import probe_ceiling as PC
from pap import build_system as bs

ROOT = pathlib.Path(__file__).resolve().parent.parent
BUDGET = 16000


def main() -> int:
    system = bs.build_system("v_lean").decode("utf-8")
    spec = ab.TASKS[1]
    pairs = [("B", G.coupon_task(spec, "B")), ("ACCEPT", A.coupon_task(spec))]
    rows = []
    for name, task in pairs:
        print(f"{name}: calling deepseek-v4-pro ...", flush=True)
        r = PC.call(system, task, BUDGET)
        code = ab._extract_code(r["text"])
        ok, why = ab._apply_and_test(spec, code) if code else (False, "empty")
        row = {"cond": name, "budget": BUDGET, "finish": r["finish"],
               "reasoning": r["reasoning"], "out": r["out"],
               "code": bool(code), "pass": ok, "why": why[:60]}
        rows.append(row)
        print(f"  finish={r['finish']} reasoning={r['reasoning']} out={r['out']} "
              f"pass={'y' if ok else 'n'}", flush=True)
    truncated = [r["cond"] for r in rows if r["finish"] == "length"]
    verdict = "untestable" if truncated else "testable"
    print(f"verdict={verdict} truncated={truncated}")
    (ROOT / "experiments" / "results" / "probe_ceiling_recheck.json").write_text(
        json.dumps({"model": "deepseek-v4-pro", "verdict": verdict, "rows": rows},
                   ensure_ascii=False, indent=2),
        encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
