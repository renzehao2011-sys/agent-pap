"""D21：门禁副作用检查 —— 跑 demo 不许动生产库。

## 为什么需要它（ERR-024）

`run.sh` 第 5 行跑 `python3 -m pap.pipeline --demo`，而 `run_once` 开头是：

    db = ROOT / "app.db"
    if db.exists():
        db.unlink()          # demo 每次干净起跑

**每跑一次门禁就清空生产库。** 实测把 42 次金标攒出的 `step=42 / tests=44`
清成 `step=6 / tests=8`。

注释里写着「demo 每次干净起跑；真实运行不删库」，但当时没有任何「真实运行」路径。

修法是 `PAP_DB=demo.db` 让 demo 走独立库。但这个修法本身也会退化——
下一个人改 `run.sh` 时可能又忘了设，或者改 `run_once` 时又硬编码回 `app.db`。

**所以要有这道检查。**

## 判据

跑一次 `pipeline --demo`，生产库的 `step` 与 `tests` 行数必须不变。

    python3 tools/check_db_side_effect.py
"""
from __future__ import annotations

import os
import pathlib
import sqlite3
import subprocess
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
DB = ROOT / "app.db"


def snapshot() -> dict:
    """生产库当前状态。库不存在时返回 count=0。"""
    if not DB.exists():
        return {"exists": False, "step": 0, "tests": 0, "runs": 0}
    conn = sqlite3.connect(DB)
    try:
        def cnt(sql: str) -> int:
            # 库刚被 unlink 后重建时 meta 是空的，fetchone() 返回 None。
            # 第一版没处理，反向验证时直接 TypeError 崩溃 —— 崩溃也算红，
            # 但形状不对：检查器应该报「step 被改变」，而不是自己挂掉。
            try:
                row = conn.execute(sql).fetchone()
                return int(row[0]) if row and row[0] is not None else 0
            except (sqlite3.Error, TypeError, IndexError):
                return 0
        return {
            "exists": True,
            "step": cnt("SELECT val FROM meta WHERE key='step'"),
            "tests": cnt("SELECT COUNT(*) FROM tests"),
            "runs": cnt("SELECT COUNT(*) FROM runs"),
        }
    finally:
        conn.close()


def check() -> list[str]:
    before = snapshot()
    env = dict(os.environ)
    env["PAP_DB"] = "demo.db"          # 与 run.sh 保持一致
    env.pop("PAP_KEEP_DB", None)
    try:
        subprocess.run([sys.executable, "-m", "pap.pipeline", "--demo"],
                       cwd=ROOT, env=env, capture_output=True, timeout=120)
    except subprocess.TimeoutExpired:
        return ["pipeline --demo 超时（120s），无法判断副作用"]
    after = snapshot()

    problems = []
    for key in ("step", "tests", "runs"):
        if before.get(key) != after.get(key):
            problems.append(
                f"生产库 {key} 被改变：{before.get(key)} → {after.get(key)}")
    if before.get("exists") and not after.get("exists"):
        problems.append("生产库被删除")
    return problems


def main() -> int:
    before = snapshot()
    if not before.get("exists"):
        print("生产库不存在，跳过（无权判断副作用）")
        return 0
    print(f"跑前：step={before['step']} tests={before['tests']} runs={before['runs']}")
    problems = check()
    after = snapshot()
    print(f"跑后：step={after['step']} tests={after['tests']} runs={after['runs']}")
    if problems:
        print("\n门禁有副作用（见 docs/ERR_TO_GATE.md 的 ERR-024）：\n")
        for p in problems:
            print(f"  {p}")
        print("\n`pipeline --demo` 必须走独立库（PAP_DB=demo.db），"
              "否则每跑一次门禁就清空一次生产数据。")
        return 1
    print("\n无副作用：demo 走独立库，生产库未被改动")
    return 0


if __name__ == "__main__":
    sys.exit(main())
