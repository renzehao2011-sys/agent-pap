"""D13：`claims.ttl_steps` 标定（现值 8，估的）。

两个问题要分开：

1. **机制对不对**（可离线验证）：UNBACKED 活到 ttl_steps 步就该被 sweep 抓到。
2. **值该是几**（需要真实数据）：claim 从建立到被验证或废弃，平均跨几步。

第 1 个现在就能答。第 2 个要攒 claims 表数据。

    python3 experiments/ttl_steps_probe.py            # 机制验证 + 真实数据检查
    python3 experiments/ttl_steps_probe.py --sweep    # 顺带扫 4/8/16/32 的冻结窗口

判据（TODO 的 D13）：UNBACKED 活 8 步 → STALE → C4 FAIL → NARROW。
8 这个数如果比实际跨越步数小，claim 会在还有效时被判过期（假 STALE）。
"""
from __future__ import annotations

import json
import pathlib
import sqlite3
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from pap import claims, store  # noqa: E402

OUT = ROOT / "experiments" / "out" / "ttl_steps_probe.json"


def fresh_db() -> sqlite3.Connection:
    conn = sqlite3.connect(":memory:")
    conn.row_factory = sqlite3.Row
    conn.executescript(store.SCHEMA)
    return conn


def mechanism() -> dict:
    """机制验证：UNBACKED claim 在第 N 步被 sweep 抓到？"""
    out = {}
    for ttl in (4, 8, 16):
        conn = fresh_db()
        cid = claims.append(conn, "测试断言：pct 分支返回 int", ttl_steps=ttl)
        stale_at = None
        for _ in range(40):
            store.bump(conn)
            got = claims.due(conn)
            if any(c["id"] == cid for c in got):
                stale_at = store.step(conn)
                break
        row = conn.execute("SELECT step,status,ttl_steps FROM claims WHERE id=?", (cid,)).fetchone()
        out[f"ttl={ttl}"] = {
            "created_at_step": row["step"],
            "status": row["status"],
            "ttl_steps": row["ttl_steps"],
            "caught_at_step": stale_at,
            "delay_steps": None if stale_at is None else stale_at - row["step"],
        }
        conn.close()
    return out


def check(mech: dict) -> list[str]:
    """机制断言：抓到时的 delay 必须 == ttl_steps（不能早也不能晚）。"""
    problems = []
    for k, v in mech.items():
        ttl = int(k.split("=")[1])
        if v["status"] != claims.UNBACKED:
            problems.append(f"{k}: 新建 claim 状态应为 UNBACKED，实际 {v['status']}")
        if v["caught_at_step"] is None:
            problems.append(f"{k}: 40 步内没被 sweep 抓到")
        elif v["delay_steps"] != ttl:
            problems.append(f"{k}: 应在第 {ttl} 步被抓，实际第 {v['delay_steps']} 步")
    return problems


def real_dist() -> dict:
    """真实数据：claims 表里 (当前step - claim.step) 的分布。"""
    p = ROOT / "app.db"
    if not p.exists():
        return {"n": 0}
    conn = sqlite3.connect(p)
    conn.row_factory = sqlite3.Row
    try:
        cur = store.step(conn) if _has_meta(conn) else 0
        rows = [dict(r) for r in conn.execute(
            "SELECT id,step,status,ttl_steps FROM claims")]
    finally:
        conn.close()
    ages = [cur - int(r["step"]) for r in rows]
    return {
        "n": len(rows),
        "current_step": cur,
        "ages": sorted(ages),
        "by_status": {s: sum(1 for r in rows if r["status"] == s)
                      for s in {r["status"] for r in rows}},
        "overdue": sum(1 for r in rows if cur - int(r["step"]) >= int(r["ttl_steps"])),
    }


def _has_meta(conn) -> bool:
    try:
        return conn.execute("SELECT 1 FROM meta LIMIT 1").fetchone() is not None
    except sqlite3.Error:
        return False


def main() -> None:
    print("=== 机制验证：UNBACKED claim 几时被 sweep 抓到 ===\n")
    mech = mechanism()
    for k, v in mech.items():
        print(f"  {k:<8} 建在第 {v['created_at_step']} 步  "
              f"抓到于第 {v['caught_at_step']} 步  delay={v['delay_steps']} 步")

    problems = check(mech)
    if problems:
        print("\n  ✗ 机制有问题：")
        for p in problems:
            print(f"    {p}")
    else:
        print("\n  ✓ 机制正确：抓到时的 delay 恰好等于 ttl_steps，不早不晚")

    real = real_dist()
    print(f"\n=== 真实数据（claims 表 {real.get('n', 0)} 条）\n")
    if real.get("n"):
        print(f"  当前 step={real['current_step']}  各 claim 年龄={real['ages']}")
        print(f"  状态分布={real['by_status']}  已过期未处理={real['overdue']}")
    if real.get("n", 0) < 20:
        print(f"\n  ⚠ {real.get('n', 0)} 条 < 20：**值该是几，不出结论**（ERR-020）")
        print("    机制已验，缺的是「claim 平均活几岁」的真实分布。")

    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps({"mechanism": mech, "problems": problems, "real": real},
                              ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"\n结果：{OUT}")

    # S3：写一行实验日志（commit / eval_version 自动带，seed 如实标 none）
    try:
        from tools.exp_log import record as _rec
        _rec(profile="light", layer="L3", param={}, seed=None,
             metric={"mechanism_ok": bool(mech), "problems": len(problems)},
             note="claims ttl_steps 机制验证")
    except Exception as _e:
        print(f"  ⚠ 实验日志未写入：{_e}")


if __name__ == "__main__":
    main()
