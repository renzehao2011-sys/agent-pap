"""D16：`ledger.test_roi(window)` 的窗口敏感性。

问题：`test_roi(conn, window=10)` 算最近 window 步内的「有信息测试占比」，
`< 0.5` 会判 ANXIETY 并冻结 3 步。**10 这个数从没标定过。**

判据（写在 TODO 的 D16）：对 window ∈ {5,10,20,40} 用同一批数据重算 ROI，
看 `<0.5` 判定的**翻转率**。<5% 不敏感，>20% 是决定性参数。

两种跑法：

    python3 experiments/roi_window_sweep.py              # 读 app.db
    python3 experiments/roi_window_sweep.py --synthetic  # 合成三种分布，验证方法

为什么两种都要：真库现在只有 2 条 tests（样本不足，见 ERR-020），
但方法对不对可以先在合成数据上验。合成不出结论，真数据也出不来。
"""
from __future__ import annotations

import json
import pathlib
import sqlite3
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
OUT = ROOT / "experiments" / "out" / "roi_window_sweep.json"
WINDOWS = (5, 10, 20, 40)
ANXIETY_LINE = 0.5


def roi_at(rows: list[dict], step: int, window: int) -> float | None:
    """复刻 ledger.test_roi 的口径：最近 window 步内 informative 占比。

    ⚠ 必须带**上界** `r["step"] <= step`。

    ledger 里查的是 `WHERE step > store.step(conn) - window`，没有上界也安全——
    因为行是在「当前 step」写入的，天然不存在未来数据。
    但这里的 rows 是**全量合成序列**，含未来 step。不加下界上界，
    w5 在 st=5 会取到 st 1..59 的 177 条，而不是 15 条 —— 第一版就这么错了。
    """
    lo = step - window
    sel = [r for r in rows if lo < r["step"] <= step]
    if not sel:
        return None
    return sum(r["informative"] for r in sel) / len(sel)


def sweep(rows: list[dict]) -> dict:
    """每个 step 上，各窗口的 ROI 与 ANXIETY 判定。"""
    steps = sorted({r["step"] for r in rows})
    by_window = {w: [] for w in WINDOWS}
    for st in steps:
        for w in WINDOWS:
            v = roi_at(rows, st, w)
            by_window[w].append({"step": st, "roi": None if v is None else round(v, 3),
                                 "anxiety": (v is not None and v < ANXIETY_LINE)})
    return {"steps": len(steps), "by_window": by_window}


def flip_rate(result: dict, base: int = 10) -> dict:
    """以 base 窗口为基准，其他窗口的判定翻转率。"""
    base_rows = result["by_window"][base]
    out = {}
    for w in WINDOWS:
        if w == base:
            continue
        other = result["by_window"][w]
        n = min(len(base_rows), len(other))
        if not n:
            out[w] = {"flip": 0, "n": 0, "rate": 0.0}
            continue
        flips = sum(1 for i in range(n) if base_rows[i]["anxiety"] != other[i]["anxiety"])
        out[w] = {"flip": flips, "n": n, "rate": round(flips / n, 3)}
    return out


# ── 合成分布：验证方法能不能区分「窗口敏感 / 不敏感」 ────────────

# 合成规模必须大于最大窗口的若干倍，否则 w20 和 w40 会覆盖同一批数据，
# 三者结果相同、翻转率恒为 0 —— 第一版用了 24 条 / 8 step，就是这么失败的。
SYNTH_STEPS = 60
SYNTH_PER_STEP = 3


def _emit(density) -> list[dict]:
    """按每个 step 的 informative 密度生成测试记录。"""
    rows = []
    for st in range(SYNTH_STEPS):
        k = round(density(st) * SYNTH_PER_STEP)
        for j in range(SYNTH_PER_STEP):
            rows.append({"step": st, "informative": int(j < k)})
    return rows


def synth_front_loaded() -> list[dict]:
    """前 10 个 step 有信息，之后全是回归（无效）。

    真实项目最常见的样子：一开始断言还有区分度，跑多了就变成摆设。
    """
    return _emit(lambda st: 0.9 if st < 10 else 0.05)


def synth_uniform() -> list[dict]:
    """密度恒为 0.5。窗口切在哪，ROI 都是 0.5 附近。"""
    return _emit(lambda st: 0.5)


def synth_decay() -> list[dict]:
    """密度从 0.7 线性降到 0.15 —— 必然穿过 0.5 判定线。

    这是最能暴露窗口敏感性的分布形态：不同窗口在穿越点附近给出相反判定。
    """
    return _emit(lambda st: 0.7 - 0.55 * st / (SYNTH_STEPS - 1))


def synth_back_loaded() -> list[dict]:
    """前期都是回归测试（无信息），后期才补上有区分度的断言。"""
    return _emit(lambda st: 0.05 if st < 50 else 0.9)


SYNTH = {
    "front_loaded": synth_front_loaded,
    "uniform": synth_uniform,
    "decay": synth_decay,
    "back_loaded": synth_back_loaded,
}


def load_db(path: pathlib.Path) -> list[dict]:
    if not path.exists():
        return []
    conn = sqlite3.connect(path)
    conn.row_factory = sqlite3.Row
    try:
        return [{"step": r["step"], "informative": int(r["informative"])}
                for r in conn.execute("SELECT step, informative FROM tests")
        ]
    finally:
        conn.close()


def report(name: str, rows: list[dict]) -> dict:
    if not rows:
        print(f"  {name:<14} 无数据")
        return {"name": name, "rows": 0}
    res = sweep(rows)
    flips = flip_rate(res)
    print(f"  {name:<14} {len(rows)} 条测试 / {res['steps']} 个 step")
    line = "  ".join(f"w{w}:{flips[w]['rate']:.0%}" for w in WINDOWS if w in flips)
    print(f"                 相对 w10 的判定翻转率 → {line}")
    return {"name": name, "rows": len(rows), "steps": res["steps"],
            "flip_vs_w10": flips, "detail": res}


def main() -> None:
    data = {"anxiety_line": ANXIETY_LINE, "windows": list(WINDOWS), "results": []}

    if "--synthetic" in sys.argv:
        print("=== 合成分布（验证方法，不是标定）\n")
        for name, fn in SYNTH.items():
            data["results"].append(report(name, fn()))
        print("\n判读：")
        print("  密度恒定 → 各窗口 ROI 接近，翻转率低，说明窗口不敏感")
        print("  密度穿越 0.5（decay）→ 翻转率显著上升，说明窗口是决定性参数")
        print("  真实数据落在哪一种，决定 w=10 该不该改。")

    rows = load_db(ROOT / "app.db")
    print(f"\n=== 真实库 app.db（{len(rows)} 条测试）\n")
    real = report("real_app_db", rows)
    data["results"].append(real)
    if len(rows) < 20:
        print(f"\n  ⚠ 样本不足：{len(rows)} 条 < 20，**不出结论**（ERR-020 的教训）")
        print("    要标定必须先攒数据：跑一批金标，让 tests 表有真实分布。")

    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
    # S3：写一行实验日志（commit / eval_version 自动带，seed 如实标 none）
    try:
        from tools.exp_log import record as _rec
        _rec(profile="light", layer="L3", param={}, seed=None,
             metric={"windows": len(data) if isinstance(data, (dict, list)) else 0}, note="test_roi 窗口扫描")
    except Exception as _e:
        print(f"  ⚠ 实验日志未写入：{_e}")
    print(f"\n结果：{OUT}")


if __name__ == "__main__":
    main()
