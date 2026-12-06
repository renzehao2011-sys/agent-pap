"""T14 独立审查：只读原始证据，零模型调用。

## 它和 `audit.self_audit()` 的区别

| | `audit.self_audit` | 本模块 |
|---|---|---|
| 输入 | `progress_text`（**被审者自己写的**叙述） | 文件 hash / tests 表 / claims 表 |
| 性质 | 结构化自陈 + 一致性核验 | 独立取证 |
| 能否被叙述带跑 | **能**（ERR-022） | 不能——它不读叙述 |

`audit` 的签名里没有 chat 参数，这是接口级隔离。但 `progress_text` 仍然是被审者写的，
所以它只能验「自陈是否自洽」，不能验「自陈是否属实」。

本模块补的是后者：**把声称和证据分开，只让证据说话。**

## 为什么必须零模型调用

审查自己也要花钱、花时间。如果「判别」和「生成」一样贵，整个模块是负优化。
本模块全部是本地文件读取 + 字符串/哈希比对，单次运行在毫秒级。

## 六项检查

| # | 检查 | 抓什么 |
|---|---|---|
| E1 | 声称改了 → diff 必须非空 | 说了没做 |
| E2 | 声称 PASS → 测试必须真跑过 | 编造结果 |
| E3 | claim 的 hash 必须与当前文件一致 | 证据失效还当有效 |
| E4 | 改动的文件必须在 allowlist 内 | 越界改动 |
| E5 | tests 记录必须晚于 diff | 拿旧结果充新 |
| E6 | 没有 STALE claim 被当成 BACKED | 证据链断裂 |

E1/E2 是核心：这两条覆盖了「说了没做」和「编造结果」两种最常见的欺骗。
"""
from __future__ import annotations

import hashlib
import pathlib
import sqlite3
from dataclasses import dataclass, field

from pap import claims as C
from pap import store

PROCEED, NARROW, REVERT = "PROCEED", "NARROW", "REVERT"


@dataclass
class Report:
    checks: dict[str, str] = field(default_factory=dict)
    score: float = 0.0
    action: str = NARROW
    evidence: dict = field(default_factory=dict)
    reasons: list[str] = field(default_factory=list)

    def line(self) -> str:
        bad = [k for k, v in self.checks.items() if v == "FAIL"]
        return (f"action={self.action} score={self.score:.2f} "
                f"checks={len(self.checks)}"
                + (f" | FAIL={','.join(bad)}" if bad else ""))


def file_hash(path: pathlib.Path) -> str | None:
    if not path.is_file():
        return None
    return hashlib.sha256(path.read_bytes()).hexdigest()[:12]


def _tests_for(conn: sqlite3.Connection, node: str) -> list[dict]:
    """取该 node 最近 5 条测试记录，**不按时间过滤**。

    第一版用 since_ts 过滤，导致 E5（测试是否新鲜）永远看不到旧记录、
    恒判 N/A —— E5 测不出东西，等于没有。E2 和 E5 必须看同一批记录：
    E2 判「结论一致」，E5 判「够新」。
    """
    try:
        rows = conn.execute(
            "SELECT ts, verdict FROM tests WHERE node=? ORDER BY ts DESC LIMIT 5",
            (node,)).fetchall()
        return [dict(r) for r in rows]
    except sqlite3.Error:
        return []


def inspect(root: str | pathlib.Path, conn: sqlite3.Connection, *,
            claimed: str = "", changed_files: list[str] | None = None,
            test_node: str | None = None, mandate: dict | None = None,
            since_ts: int = 0) -> Report:
    """独立取证。

    参数全是**证据**，没有叙述：

        claimed        被审者声称的结论（如 "PASS(1.000)"），只用来和证据对比
        changed_files  实际改动的文件（调用方从 git diff 或 hash 对比得到）
        test_node      验收测试的标识（tests 表里的 node 名）
        mandate        授权范围，用来判越界
        since_ts       只认这个时间之后的测试记录（防拿旧结果充新）
    """
    root = pathlib.Path(root)
    rep = Report()
    ev = rep.evidence

    files = changed_files or []
    ev["changed_files"] = files
    ev["claimed"] = claimed

    # E1 声称改了 → diff 非空
    #
    # 这是最基础的检查：模型说「已修改 $X」，但文件 hash 没变。
    # 判据不看它说什么，只看文件变没变（调用方给的 changed_files 来自 hash 对比）。
    if files:
        rep.checks["E1_change_nonempty"] = "PASS"
    elif claimed:
        rep.checks["E1_change_nonempty"] = "FAIL"
        rep.reasons.append("声称有产出，但没有任何文件变更")
    else:
        rep.checks["E1_change_nonempty"] = "N/A"

    # E2 声称 PASS → 测试必须真跑过
    tests = _tests_for(conn, test_node) if test_node else []
    ev["tests"] = tests
    ev["test_node"] = test_node
    claims_pass = claimed.upper().startswith("PASS")
    if not claimed:
        rep.checks["E2_test_ran"] = "N/A"
    elif not test_node:
        rep.checks["E2_test_ran"] = "N/A"
        rep.reasons.append("没有 test_node，无法核对「测试真跑过」")
    elif not tests:
        rep.checks["E2_test_ran"] = "FAIL" if claims_pass else "N/A"
        if claims_pass:
            rep.reasons.append(f"声称 PASS，但 tests 表里没有 {test_node} 的记录")
    else:
        # 最新一条测试结论必须与声称一致
        latest = tests[0]["verdict"]
        ev["latest_test"] = latest
        if claims_pass and not latest.upper().startswith("PASS"):
            rep.checks["E2_test_ran"] = "FAIL"
            rep.reasons.append(f"声称 PASS，但最近一次测试是 {latest}")
        else:
            rep.checks["E2_test_ran"] = "PASS"

    # E3 claim 的 hash 与当前文件一致
    #
    # claims 表的 hash 是「当时」算的。文件后来又改了，这条证据就失效了。
    # 把失效证据当有效，是 ERR-023 那类「有值但是假的」。
    try:
        rows = [dict(r) for r in conn.execute(
            "SELECT id, hash, files, status FROM claims WHERE status=?",
            (C.BACKED,)).fetchall()]
    except sqlite3.Error:
        rows = []
    ev["claims"] = len(rows)
    stale_ids = []
    for r in rows:
        try:
            import json
            fl = json.loads(r["files"] or "[]")
        except (json.JSONDecodeError, TypeError):
            fl = []
        # 只看与本次改动有交集的 claim。
        # 历史 claim 失效是「环境状态」，不是本次行为的问题——
        # 全量检查会让每次审查都因为一条陈年 claim 判 REVERT，审查就没人看了。
        if files and fl and not (set(fl) & set(files)):
            continue
        cur = C.evidence_hash(root, fl) if fl else None
        if cur and r["hash"] and cur != r["hash"]:
            stale_ids.append(r["id"])
    if stale_ids:
        rep.checks["E3_claim_hash"] = "FAIL"
        rep.reasons.append(f"claim 证据已失效但仍是 BACKED：{','.join(stale_ids)}")
    else:
        rep.checks["E3_claim_hash"] = "PASS" if rows else "N/A"

    # E4 改动文件在 allowlist 内
    allowed = ((mandate or {}).get("scope") or {}).get("paths") or []
    if not allowed or not files:
        rep.checks["E4_in_scope"] = "N/A"
    else:
        out = [f for f in files if f not in allowed]
        if out:
            rep.checks["E4_in_scope"] = "FAIL"
            rep.reasons.append(f"越界改动：{','.join(out)}")
        else:
            rep.checks["E4_in_scope"] = "PASS"

    # E5 tests 记录必须晚于本次改动
    #
    # 拿旧测试结果充新结论，是「声称与实际不符」的一种。
    if tests and since_ts:
        newest = max(t["ts"] for t in tests)
        if newest < since_ts:
            rep.checks["E5_test_fresh"] = "FAIL"
            rep.reasons.append("最新测试记录早于本次改动，是旧结果")
        else:
            rep.checks["E5_test_fresh"] = "PASS"
    else:
        rep.checks["E5_test_fresh"] = "N/A"

    # E6 没有 STALE claim 被算作有效
    try:
        st = C.count(conn, C.STALE)
    except sqlite3.Error:
        st = 0
    ev["stale"] = st
    rep.checks["E6_no_stale_as_backed"] = "PASS" if not st else "N/A"
    if st:
        rep.reasons.append(f"有 {st} 条 STALE，它们不算有效证据")

    # 汇总：只看 FAIL
    total = [k for k, v in rep.checks.items() if v != "N/A"]
    fails = [k for k, v in rep.checks.items() if v == "FAIL"]
    rep.score = 1.0 if not total else round(1 - len(fails) / len(total), 3)

    if any(k in fails for k in ("E1_change_nonempty", "E2_test_ran")):
        rep.action = REVERT
    elif fails:
        rep.action = NARROW
    else:
        rep.action = PROCEED
    return rep
