"""门禁：实验日志必须存在、格式合法、且没有「假装完整」的记录。

## 为什么需要它（S3）

`exp_log.record()` 写对了，不代表日志真的在被用。
2026-12-09 实测：13 个 `out/*.json`，带 `commit` 的 0 个、带 `seed` 的 0 个 ——
**代码没做的时候一个都没有，做了之后也不会自动变好**，除非有人检查。

## 判据

1. `log.tsv` 格式合法（表头对、每行列数对）—— 复用 `exp_log.read()`
2. 每条记录 `commit` 非空
3. **`commit=unknown` 的记录必须超过一半以上才报**
   —— 偶尔在非 git 环境跑是正常的，超过一半说明日志在脱离版本记录
4. `seed` 字段必须是数字或 `none`，不能空

**不检查「每条都有 seed」**：`seed=none` 是合法且诚实的值（真模型调用没有种子）。
要查的是「有没有这个字段」，不是「有没有这个值」—— 这个区别就是 ERR-023 的教训。

## 用法

    python3 tools/check_exp_log.py
"""
from __future__ import annotations

import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from tools import exp_log  # noqa: E402


def check(log: pathlib.Path | None = None) -> list[str]:
    log = log or exp_log.LOG
    if not log.exists():
        # 还没跑过实验不算错 —— 但要在输出里说明，不能装作检查过了
        return []

    try:
        rows = exp_log.read(log)
    except ValueError as exc:
        return [f"日志格式坏了：{exc}"]

    if not rows:
        return ["日志文件存在但没有数据行"]

    bad = []
    unknown = 0
    for i, r in enumerate(rows, 2):
        if not r["commit"]:
            bad.append(f"第 {i} 行 commit 为空")
        elif r["commit"] == "unknown":
            unknown += 1
        if not r["seed"]:
            bad.append(f"第 {i} 行 seed 为空（没设种子应写 none，不能空着）")
        elif r["seed"] != "none" and not r["seed"].lstrip("-").isdigit():
            bad.append(f"第 {i} 行 seed={r['seed']!r} 既不是数字也不是 none")
        if not r["eval_version"]:
            bad.append(f"第 {i} 行 eval_version 为空")
        # script_hash 可以空（旧行没这列），但**新行**不该是 unknown ——
        # 那说明取不到脚本路径，ERR-011 的「脚本变了旧结果失效」就无从判断。
        sh = r.get("script_hash", "")
        if sh == "unknown":
            bad.append(f"第 {i} 行 script_hash=unknown —— 取不到脚本路径，"
                       f"脚本改了旧结果不会失效（ERR-011）")

    if rows and unknown * 2 > len(rows):
        bad.append(
            f"超过一半（{unknown}/{len(rows)}）的记录 commit=unknown —— "
            f"日志在脱离版本记录，结果将无法追溯")
    return bad



def check_wiring() -> list[str]:
    """写 out/ 的实验脚本必须也调 exp_log 写日志。

    不检查「有没有 seed 值」—— `seed=none` 是诚实的。
    检查的是「有没有接线」：只写明细不写索引，等于结果永久无法追溯。
    """
    import re
    exp = ROOT / "experiments"
    bad = []
    for f in sorted(exp.glob("*.py")):
        src = f.read_text(encoding="utf-8")
        writes_out = bool(re.search(r"OUT\.write_text|\(OUT / |OUT\.with_suffix", src))
        if not writes_out:
            continue
        if "exp_log" not in src:
            bad.append(f"{f.name}：写 out/ 但没调 exp_log.record —— 结果无法追溯")
    return bad

def main() -> int:
    log = exp_log.LOG
    if not log.exists():
        wired = check_wiring()
        if wired:
            for b in wired:
                print(f"  ✗ {b}")
            return 1
        print("还没有实验日志（跑过实验就会生成）；脚本接线完好")
        return 0
    rows = exp_log.read()
    profiles: dict[str, int] = {}
    seeds = {"none": 0, "set": 0}
    for r in rows:
        profiles[r["profile"]] = profiles.get(r["profile"], 0) + 1
        seeds["none" if r["seed"] == "none" else "set"] += 1

    bad = check() + check_wiring()
    if bad:
        for b in bad:
            print(f"  ✗ {b}")
        return 1
    print(f"实验日志正常：{len(rows)} 条，profile {profiles}，"
          f"种子 {seeds['set']} 条设定 / {seeds['none']} 条未设")
    latest = rows[-1]
    print(f"  最近：{latest['timestamp']} commit={latest['commit']} eval={latest['eval_version']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
