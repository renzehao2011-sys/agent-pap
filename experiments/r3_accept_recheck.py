"""r3_accept_recheck.py —— R3 ACCEPT 末尾禁令的当前复核。

预注册（跑前固定）：
- 模型 deepseek-flash，`ab._call` 温度 0，budget 5000；system 固定 v_lean。
- 两条件：B（骨架 + 完整 docstring，见 granularity.coupon_task / num_task）
  与 ACCEPT（B + 末尾硬约束，见 accept_probe）。
- 两域：coupon 6 任务 ×5 次、numeric 3 任务 ×5 次；每条件共 45 次。
- 记录 PASS / 字段漂移 / 不出码 / 其它；分开报域，不用总 PASS 一个数。
- 输出 experiments/results/accept_recheck.json，不覆盖旧 accept_probe.json /
  granularity.json。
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
from pap import build_system as bs
from pap import step_run as S

ROOT = pathlib.Path(__file__).resolve().parent.parent
MODEL = "deepseek-flash"
BUDGET = 5000
REPEATS = 5
SYSTEM = bs.build_system("v_lean").decode("utf-8")


def tasks(cond: str):
    if cond == "B":
        yield "coupon", ab.TASKS, lambda spec: G.coupon_task(spec, "B")
        yield "numeric", S.SPECS, lambda spec: G.num_task(spec, "B")
    else:
        yield "coupon", ab.TASKS, A.coupon_task
        yield "numeric", S.SPECS, A.num_task


def main() -> int:
    rows = []
    for cond in ("B", "ACCEPT"):
        for domain, cases, mk in tasks(cond):
            for spec in cases:
                for run in range(1, REPEATS + 1):
                    r = ab._call(SYSTEM, mk(spec), BUDGET, MODEL)
                    code = ab._extract_code(r["text"])
                    ok, why = ab._apply_and_test(spec, code) if code else (False, "empty")
                    drift = G.detect_drift(code) if code else []
                    row = {"cond": cond, "domain": domain,
                           "task": spec.get("id") or spec["file"], "run": run,
                           "code": bool(code), "pass": ok, "drift": drift,
                           "class": G.census(code, ok), "why": why[:60]}
                    rows.append(row)
                    print(f"{cond:6s} {domain:7s} {row['task']:12s} #{run} "
                          f"pass={'y' if ok else 'n'} {row['class']}",
                          flush=True)
    print("\n── R3 汇总（分开报域）──")
    for cond in ("B", "ACCEPT"):
        for domain in ("coupon", "numeric"):
            sel = [r for r in rows if r["cond"] == cond and r["domain"] == domain]
            classes = {k: sum(1 for r in sel if r["class"] == k)
                       for k in ("字段漂移", "不出码", "其它")}
            print(f"  {cond:6s} {domain:7s} PASS {sum(r['pass'] for r in sel)}/{len(sel)} "
                  f"| {classes}")
    (ROOT / "experiments" / "results" / "accept_recheck.json").write_text(
        json.dumps({"model": MODEL, "budget": BUDGET, "repeats": REPEATS,
                    "system_bytes": len(SYSTEM.encode()), "rows": rows},
                   ensure_ascii=False, indent=2),
        encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
