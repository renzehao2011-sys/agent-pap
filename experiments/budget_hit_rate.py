"""D15：`step_run.BUDGET=5000` 的撞限率。

问题：单步 token 预算 5000 从没标定过。
判据（TODO 的 D15）：撞限率 > 10% → 太紧会截断；< 1% → 死参数。

    python3 experiments/budget_hit_rate.py
    python3 experiments/budget_hit_rate.py --synthetic   # 合成分布，验证方法

读**单轮** token 分布。样本不足 20 条时**不出结论**（ERR-020 的教训）。

⚠ 口径：必须用**每轮**的 token，不能用 `runs.tokens_out`。
那是整任务累加（实测 559~18101），`BUDGET=5000` 却是单步预算，
拿累加值算撞限率会把正常的多轮任务全判成超限。
单轮值记在 `experiments/out/bigfile_t12.json` 的 `turn_tokens` 里。
"""
from __future__ import annotations

import json
import pathlib
import sqlite3
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
OUT = ROOT / "experiments" / "out" / "budget_hit_rate.json"
BUDGET = 5000
MIN_SAMPLES = 20


def analyze(values: list[int], budget: int = BUDGET) -> dict:
    """撞限率 + 分位数。撞限 = tokens_out 达到或超过预算的 95%。"""
    if not values:
        return {"n": 0}
    vs = sorted(values)
    near = budget * 0.95
    hits = sum(1 for v in vs if v >= near)
    return {
        "n": len(vs),
        "budget": budget,
        "near_line": near,
        "hits": hits,
        "hit_rate": round(hits / len(vs), 4),
        "min": vs[0],
        "p50": vs[len(vs) // 2],
        "p95": vs[max(0, int(len(vs) * 0.95) - 1)],
        "max": vs[-1],
    }


def verdict(a: dict) -> str:
    """三态：太紧 / 死参数 / 看不出。"""
    if a.get("n", 0) < MIN_SAMPLES:
        return "样本不足，不出结论"
    r = a["hit_rate"]
    if r > 0.10:
        return "太紧：截断会丢内容，应提高预算"
    if r < 0.01:
        return "死参数：几乎不撞限，可降可删"
    return f"合理区间（撞限率 {r:.1%}）"


def load_db(path: pathlib.Path) -> list[int]:
    """从 experiments/out 的实验结果里读**单轮** token。

    runs 表只有整任务累加值，口径不对（见模块 docstring），所以不读它。
    """
    src = path.parent / "experiments" / "out" / "bigfile_t12.json"
    if not src.exists():
        return []
    try:
        rows = json.loads(src.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError):
        return []
    out = []
    for r in rows if isinstance(rows, list) else []:
        out.extend(r.get("turn_tokens") or [])
    return out


def synth(kind: str) -> list[int]:
    """三种形态，用来验证「撞限率」这个指标能不能区分。"""
    if kind == "tight":
        # 大多数接近预算上限：预算太紧
        return [4200, 4500, 4800, 4900, 4950, 4990] * 6
    if kind == "loose":
        # 全都远低于上限：预算是死参数
        return [200, 300, 400, 500, 600, 800] * 6
    # 混合：少数撞限
    return [300, 400, 500, 600, 700, 4900]


def main() -> None:
    data = {"budget": BUDGET, "min_samples": MIN_SAMPLES, "results": []}

    if "--synthetic" in sys.argv:
        print("=== 合成分布（验证指标，不是标定）\n")
        for kind in ("tight", "loose", "mixed"):
            a = analyze(synth(kind))
            v = verdict(a)
            print(f"  {kind:<8} n={a['n']:<4} 撞限率={a['hit_rate']:.1%}  p50={a['p50']}  → {v}")
            data["results"].append({"kind": kind, **a, "verdict": v})
        print("\n判读：tight 该判太紧、loose 该判死参数。分不开就是指标坏了。")

    vals = load_db(ROOT / "app.db")
    a = analyze(vals)
    print(f"\n=== 金标实测单轮 token（{a.get('n', 0)} 轮）\n")
    if a.get("n"):
        print(f"  撞限率={a['hit_rate']:.1%}  p50={a['p50']}  p95={a['p95']}  max={a['max']}")
    v = verdict(a)
    print(f"  → {v}")
    data["results"].append({"kind": "real", **a, "verdict": v})
    if a.get("n", 0) < MIN_SAMPLES:
        print(f"\n  ⚠ {a.get('n', 0)} 条 < {MIN_SAMPLES}：**不出结论**。")
        print("    要标定先攒数据：跑一批金标，让 runs 表有真实 tokens_out 分布。")

    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
    # S3：写一行实验日志（commit / eval_version 自动带，seed 如实标 none）
    try:
        from tools.exp_log import record as _rec
        _rec(profile="light", layer="L1", param={}, seed=None,
             metric={"keys": len(data) if isinstance(data, dict) else 0}, note="缓存命中率与预算")
    except Exception as _e:
        print(f"  ⚠ 实验日志未写入：{_e}")
    print(f"\n结果：{OUT}")


if __name__ == "__main__":
    main()
