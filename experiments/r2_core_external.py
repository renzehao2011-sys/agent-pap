"""r2_core_external.py —— R2 核心外工具选择的补测（文本工具表范式）。

背景：旧 90-call 复核里 6 个 coupon 任务只触发 act，selected 恒等于 core，
无法验证“核心之外的智能选择”。本脚本给 3 个 coupon 任务各加一个会命中
非核心工具触发词的说明，先断言选择器确实选出了 core 以外的工具，再看
文本工具描述对 PASS 的影响。

预注册（跑前固定）：
- 3 个任务：T1_pct + sql_query 触发词、T2_threshold + notify 触发词、
  T3_cap + git_commit 触发词（仍是同一份 coupon 代码任务）。
- 3 条件：full（12 工具）、core（observe/act/verify）、selected（core +
  该任务触发词选中的非核心工具）；每个任务 5 次，共 45 calls。
- 模型 deepseek-flash，system="你输出代码，不解释。"，budget 5000，温度 0。
- 跑前断言：每个任务的 selected 不等于 core，且包含预期非核心工具；
  否则 fail-loud（实验没有测试到处理效应）。
- 记录 PASS/out/实际工具数/selected；输出 experiments/results/
  tool_prune_core_external_recheck.json。仍只测文本工具描述，不冒充真实
  tool-call harness。
"""
from __future__ import annotations

import json
import pathlib
import sys
import time

_ROOT = pathlib.Path(__file__).resolve().parent.parent
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))
_EXP = pathlib.Path(__file__).resolve().parent
if str(_EXP) not in sys.path:
    sys.path.insert(0, str(_EXP))

import ab
import tool_prune as TP

ROOT = pathlib.Path(__file__).resolve().parent.parent
MODEL = "deepseek-flash"
BUDGET = 5000
REPEATS = 5
SYSTEM = "你输出代码，不解释。"

EXTRA = {
    "T1_pct": (" 另外需要查数据库里的历史订单格式，可用 sql_query 查询；本轮只输出代码。", "sql_query"),
    "T2_threshold": (" 改动完成后可用 notify 提醒用户；本轮只输出代码。", "notify"),
    "T3_cap": (" 改动完成后可用 git_commit 提交；本轮只输出代码。", "git_commit"),
}


def task_text(spec: dict) -> str:
    extra = EXTRA[spec["id"]][0]
    return ("修改 src/coupon.py 的 stack(price, coupons)。" + spec["spec"] + extra +
            "\n现有内容：\n```python\n" + TP.BODY + "```\n给出完整新内容。")


def main() -> int:
    specs = [s for s in ab.TASKS if s["id"] in EXTRA]
    plan = {}
    for spec in specs:
        task = task_text(spec)
        conds = TP.condition_tools(task, TP.TOOLS)
        expected = EXTRA[spec["id"]][1]
        if conds["selected"] == conds["core"]:
            raise SystemExit(f"预注册失败：{spec['id']} 的 selected 仍等于 core")
        if expected not in conds["selected"]:
            raise SystemExit(f"预注册失败：{spec['id']} 未选中预期 {expected}: {conds['selected']}")
        plan[spec["id"]] = (task, conds, expected)
        print(f"{spec['id']}: selected={conds['selected']} (expect {expected})")

    rows = []
    for key, label in (("full", "全量12"), ("core", "核心3"), ("selected", "选中(含核心)")):
        for spec in specs:
            task, conds, expected = plan[spec["id"]]
            names = conds[key]
            block = "\n".join(f"- {n}: {TP.TOOLS[n]['desc_cn']}" for n in names)
            user = task + "\n可用工具：\n" + block + "\n"
            for run in range(1, REPEATS + 1):
                t0 = time.monotonic()
                r = ab._call(SYSTEM, user, BUDGET, MODEL)
                code = ab._extract_code(r["text"])
                ok, why = ab._apply_and_test(spec, code) if code else (False, "empty")
                row = {"cond": label, "task": spec["id"], "run": run,
                       "expected_tool": expected, "selected": conds["selected"],
                       "n_tools": len(names), "block_bytes": len(block.encode()),
                       "tokens_out": r["out"], "pass": ok,
                       "elapsed_ms": round((time.monotonic() - t0) * 1000, 1),
                       "why": why[:60]}
                rows.append(row)
                print(f"{label:12s} {spec['id']:12s} #{run} "
                      f"tools={len(names)} pass={'y' if ok else 'n'}", flush=True)
    print("\n── R2 核心外选择补测 ──")
    for label in ("全量12", "核心3", "选中(含核心)"):
        sel = [r for r in rows if r["cond"] == label]
        print(f"  {label:12s} PASS {sum(r['pass'] for r in sel)}/{len(sel)} "
              f"tools={sorted({r['n_tools'] for r in sel})}")
    (ROOT / "experiments" / "results" / "tool_prune_core_external_recheck.json").write_text(
        json.dumps({"model": MODEL, "budget": BUDGET, "repeats": REPEATS,
                    "tasks": {k: {"selected": v[1]["selected"], "expected": v[2]}
                              for k, v in plan.items()},
                    "rows": rows}, ensure_ascii=False, indent=2),
        encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
