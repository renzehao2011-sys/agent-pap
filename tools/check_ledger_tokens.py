"""D19：账本 token 数据检查 —— 记了账的 run 必须带真 token。

## 和 check_ledger_honesty.py 的分工

那个查**代码形状**（AST 扫 `record_run`，tokens_out 只能来自 `Result.tokens_out`）。

这个查**实际数据**：

> 代码写对了，数据也可能是 0。

ERR-023 的前半段就是这样：`record_run` 的调用处写着 `tokens_out=res.tokens_out`，
看着对；但 `res.tokens_out` 全是 0，因为上游 `llm.call` 的 usage 被 lambda 吞了。
**静态检查抓不到这种。** 只有查表能抓到。

## 判据

`runs` 表里调过模型的 kind，`tokens_out` 必须 > 0。

不调模型的 kind 允许 0（0 是诚实的「我没调模型」）：

    audit     结构化自陈，不调模型
    demo      确定性演示，不调模型
    compile   只编意图，不调模型
    handoff   交回给用户，不调模型

其余 kind（`golden` / `exec` / 将来新增的）一律要求 > 0。

**新增 kind 时如果它不调模型，必须加进 `NO_MODEL_KINDS`**，
否则门禁会亮红灯 —— 这是故意的：宁可逼人显式声明，也不要默默放过。

## 反向验证

`tests/test_ledger_tokens.py` 会插一行 `kind='golden', tokens_out=0`，
确认门禁报错。门禁本身亮绿灯不算通过。

    python3 tools/check_ledger_tokens.py
"""
from __future__ import annotations

import pathlib
import sqlite3
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

# 不调模型的 kind：tokens_out=0 是正确的
NO_MODEL_KINDS = {"audit", "demo", "compile", "handoff"}


def check(db: pathlib.Path | str | None = None) -> list[str]:
    """返回问题列表，空表示通过。"""
    db = pathlib.Path(db or (ROOT / "app.db"))
    if not db.exists():
        return []          # 还没跑过任何东西，不判

    conn = sqlite3.connect(db)
    conn.row_factory = sqlite3.Row
    try:
        rows = conn.execute(
            "SELECT kind, COUNT(*) AS n, "
            "SUM(CASE WHEN tokens_out>0 THEN 1 ELSE 0 END) AS pos_n "
            "FROM runs GROUP BY kind ORDER BY kind").fetchall()
    finally:
        conn.close()

    bad = []
    for r in rows:
        kind = r["kind"] or "(null)"
        n = r["n"] or 0
        nonzero = r["pos_n"] or 0          # 有 token 的行数
        if kind in NO_MODEL_KINDS:
            continue
        if n and nonzero == 0:
            bad.append(
                f"runs.kind={kind!r}：{n} 行里 tokens_out>0 的 {nonzero} 行 —— "
                f"这个 kind 应该调模型，token 全 0 说明记账链路断了（ERR-023）")
        elif n and nonzero * 2 < n:      # 严格少于一半（n//2 在 n=3 时会把 1 当成一半）
            # 一半以上是 0：可能部分链路漏记，警告但不阻断
            bad.append(
                f"runs.kind={kind!r}：{n} 行里只有 {nonzero} 行 tokens_out>0 —— "
                f"超过一半是 0，链路可能部分漏记")
    return bad


def main() -> int:
    bad = check()
    if not bad:
        db = ROOT / "app.db"
        if db.exists():
            conn = sqlite3.connect(db)
            try:
                rows = conn.execute(
                    "SELECT kind, COUNT(*) n, SUM(CASE WHEN tokens_out>0 THEN 1 ELSE 0 END) z "
                    "FROM runs GROUP BY kind ORDER BY kind").fetchall()
            finally:
                conn.close()
            for kind, n, z in rows:
                tag = "不调模型" if kind in NO_MODEL_KINDS else "要求 >0"
                print(f"  {kind:<10} {n:>4} 行，有 token {z:>4} 行   [{tag}]")
        print("账本 token 检查通过")
        return 0

    for msg in bad:
        print(f"  ✗ {msg}")
    return 1


if __name__ == "__main__":
    sys.exit(main())
