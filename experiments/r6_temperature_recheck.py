"""r6_temperature_recheck.py —— R6 温度控制旧结论的当前复核。

预注册（跑前固定）：
- 模型 deepseek-flash，system=v_lean，3 个 coupon 任务（T1/T2/T3）。
- 温度 0.0 与 1.0 各对同一任务重复 3 次（2×3×3=18 calls），budget 5000。
- 只判断当前 endpoint 下：同输入同温度的 3 次输出是否逐字节相同；0 与 1.0
  的输出长度/字节差异是否有可见区别。记录 text_sha/chars/out/reasoning/finish/pass。
- 不用它直接下“温度有效/无效”的机制结论；只报当前实测。
- 输出 experiments/results/temperature_recheck.json。
"""
from __future__ import annotations

import hashlib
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
from pap import build_system as bs

ROOT = pathlib.Path(__file__).resolve().parent.parent
MODEL = "deepseek-flash"
BUDGET = 5000
REPEATS = 3
TEMPS = (0.0, 1.0)
SYSTEM = bs.build_system("v_lean").decode("utf-8")
TASKS = ab.TASKS[:3]


def main() -> int:
    rows = []
    for temp in TEMPS:
        for spec in TASKS:
            user = ("修改 src/coupon.py 的 stack(price, coupons)。" + spec["spec"] +
                    "\n给出 src/coupon.py 的完整新内容。")
            for run in range(1, REPEATS + 1):
                r = ab._call(SYSTEM, user, BUDGET, MODEL, temperature=temp)
                text = r["text"]
                code = ab._extract_code(text)
                ok, why = ab._apply_and_test(spec, code) if code else (False, "empty")
                row = {"temp": temp, "task": spec["id"], "run": run,
                       "text_sha": hashlib.sha256(text.encode()).hexdigest()[:16],
                       "chars": len(text), "out": r["out"], "in": r["in"],
                       "reasoning": r["reasoning"], "finish": r["finish"],
                       "pass": ok, "why": why[:60]}
                rows.append(row)
                print(f"T={temp} {spec['id']:12s} #{run} out={r['out']:4d} "
                      f"chars={len(text):4d} sha={row['text_sha']} pass={'y' if ok else 'n'}",
                      flush=True)
    print("\n── R6 汇总 ──")
    for temp in TEMPS:
        for spec in TASKS:
            sel = [r for r in rows if r["temp"] == temp and r["task"] == spec["id"]]
            distinct = len({r["text_sha"] for r in sel})
            print(f"  T={temp} {spec['id']:12s} 字节不同输出 {distinct}/{len(sel)} "
                  f"out 中位 {sorted(r['out'] for r in sel)[len(sel)//2]}")
    (ROOT / "experiments" / "results" / "temperature_recheck.json").write_text(
        json.dumps({"model": MODEL, "budget": BUDGET, "repeats": REPEATS,
                    "temps": list(TEMPS), "rows": rows},
                   ensure_ascii=False, indent=2),
        encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
