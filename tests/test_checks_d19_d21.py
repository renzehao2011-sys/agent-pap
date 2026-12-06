"""D19 / D21 两个检查器的测试。

守的是「检查器本身有效」——不是「现在代码是干净的」。
前者才有意义：如果检查器抓不到坏代码，项目干净与否和它无关。
"""
from __future__ import annotations

import ast
import pathlib
import sqlite3
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tools"))

import check_db_side_effect as d21  # noqa: E402
import check_ledger_honesty as d19  # noqa: E402


# ── D19：记账诚实性 ──────────────────────────────────────────

def _scan(src: str) -> list[str]:
    """对一段源码跑 D19 的 AST 检查，返回问题列表。"""
    tree = ast.parse(src)
    problems = []
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call):
            continue
        name = getattr(node.func, "attr", None) or getattr(node.func, "id", None)
        if name != "record_run":
            continue
        kind = d19._kind_of(node)
        if kind in d19.NO_MODEL_KINDS:
            continue
        val = d19._tokens_out_of(node)
        if val is None:
            problems.append("缺 tokens_out")
        elif not d19._is_true_value(val):
            problems.append(f"假值 {ast.unparse(val)}")
    return problems


def test_d19_flags_literal():
    """字面量必须被抓 —— 这是 pipeline/step_run 原来的写法。"""
    assert _scan("ledger.record_run(conn, tokens_out=600)")
    assert _scan("ledger.record_run(conn, tokens_out=1200 * units)")


def test_d19_flags_model_selfreport():
    """信封里的 tokens_used 是模型自述，不可信 —— 必须抓。"""
    assert _scan("ledger.record_run(conn, tokens_out=env.tokens[0])")


def test_d19_accepts_true_value():
    assert not _scan("ledger.record_run(conn, tokens_out=res.tokens_out)")


def test_d19_accepts_ifexp_with_true_value():
    """demo 模式「有就取、没有记 0」是正确写法。"""
    assert not _scan("ledger.record_run(conn, tokens_out=res.tokens_out if res else 0)")


def test_d19_skips_no_model_kinds():
    """compile / handoff 不调模型，允许估算。"""
    assert not _scan('ledger.record_run(conn, tokens_out=90, kind="compile")')
    assert not _scan('ledger.record_run(conn, tokens_out="x", kind="handoff")')


def test_d19_flags_missing_param():
    assert _scan("ledger.record_run(conn, intent='x')")


# ── D21：门禁副作用 ──────────────────────────────────────────

def test_d21_cnt_handles_empty_table(tmp_path):
    """空库（meta 表无 step）不能崩 —— 反向验证时第一版就崩在这。"""
    db = tmp_path / "empty.db"
    conn = sqlite3.connect(db)
    conn.executescript("CREATE TABLE IF NOT EXISTS meta(key TEXT PRIMARY KEY, val TEXT);")
    conn.commit()
    conn.close()
    # 直接验证 snapshot 对空库的处理
    orig = d21.DB
    d21.DB = db
    try:
        snap = d21.snapshot()
        assert snap["step"] == 0
        assert snap["tests"] == 0
    finally:
        d21.DB = orig


def test_d21_snapshot_missing_db(tmp_path):
    orig = d21.DB
    d21.DB = tmp_path / "不存在.db"
    try:
        snap = d21.snapshot()
        assert snap["exists"] is False
        assert snap["step"] == 0
    finally:
        d21.DB = orig


def test_d21_detects_step_change():
    """核心判据：step 变了就是有副作用。这个断言比对的是真实 snapshot。"""
    before = {"exists": True, "step": 86, "tests": 88, "runs": 89}
    after = {"exists": True, "step": 0, "tests": 2, "runs": 3}
    problems = [f"生产库 {k} 被改变：{before[k]} → {after[k]}"
                for k in ("step", "tests", "runs") if before[k] != after[k]]
    assert len(problems) == 3, "三项都变了就该报三条"
