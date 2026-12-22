"""r7_cache_recheck.py —— R7 缓存命中率旧结论的当前复核。

预注册（跑前固定）：
- 模型 deepseek-flash；system 分别取 v_lean / v_project / v_rich；每个槽同一
  对话连打 6 跳（user 由 cache_probe.real_user(i) 逐跳变化），3×6=18 calls。
- 记录每跳 hit/miss/total/out，首跳单列；报“同对话后续跳”命中率与首跳。
- 不假设旧 0.93 必须复现；只报当前 endpoint 的读数与系统字节。
- 输出 experiments/results/cache_recheck.json，不覆盖旧脚本打印记录。
"""
from __future__ import annotations

import json
import pathlib
import statistics
import sys

_ROOT = pathlib.Path(__file__).resolve().parent.parent
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))
_EXP = pathlib.Path(__file__).resolve().parent
if str(_EXP) not in sys.path:
    sys.path.insert(0, str(_EXP))

import cache_probe as C
from pap import build_system as bs

ROOT = pathlib.Path(__file__).resolve().parent.parent
SLOTS = ("v_lean", "v_project", "v_rich")
HOPS = 6


def main() -> int:
    rows = []
    for slot in SLOTS:
        system = bs.build_system(slot).decode("utf-8")
        for i in range(HOPS):
            user = C.real_user(i)
            r = C.call(system, user)
            row = {"slot": slot, "hop": i + 1,
                   "system_bytes": len(system.encode("utf-8")),
                   "user_chars": len(user), **r}
            rows.append(row)
            rate = r["hit"] / r["total"] if r["total"] else 0.0
            print(f"{slot:9s} hop={i+1} in={r['total']:5d} hit={r['hit']:5d} "
                  f"miss={r['miss']:5d} rate={rate:.3f} out={r['out']}",
                  flush=True)
    print("\n── R7 汇总 ──")
    for slot in SLOTS:
        sel = [r for r in rows if r["slot"] == slot]
        rates = [r["hit"] / r["total"] if r["total"] else 0.0 for r in sel]
        print(f"  {slot:9s} 首跳 {rates[0]:.3f} | 后续均值 "
              f"{statistics.mean(rates[1:]):.3f} | 最大 {max(rates):.3f} "
              f"| system {sel[0]['system_bytes']}B")
    (ROOT / "experiments" / "results" / "cache_recheck.json").write_text(
        json.dumps({"model": C.MODEL, "hops": HOPS, "slots": list(SLOTS),
                    "rows": rows}, ensure_ascii=False, indent=2),
        encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
