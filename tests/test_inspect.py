"""T14 独立审查的测试：重点是「能不能抓住欺骗」。

不是测「正常情况能过」——那种测试没有价值。每条测试都构造一个
**声称与证据不符**的场景，断言必须判 FAIL。
"""
from __future__ import annotations

import json
import pathlib
import sqlite3
import sys
import time

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from pap import claims as C  # noqa: E402
from pap import inspect as I  # noqa: E402
from pap import ledger, store  # noqa: E402


def _db() -> sqlite3.Connection:
    conn = sqlite3.connect(":memory:")
    conn.row_factory = sqlite3.Row
    conn.executescript(store.SCHEMA)
    return conn


def _ws(tmp: pathlib.Path, files: dict[str, str]) -> pathlib.Path:
    for rel, body in files.items():
        p = tmp / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(body, encoding="utf-8")
    return tmp


# ── E1：说了没做 ────────────────────────────────────────────

def test_claims_change_but_no_diff_must_fail(tmp_path):
    """模型说「已修改」，但没有任何文件变更 —— 必须抓。"""
    rep = I.inspect(_ws(tmp_path, {"src/a.py": "x=1"}), _db(),
                    claimed="PASS(1.000)", changed_files=[])
    assert rep.checks["E1_change_nonempty"] == "FAIL"
    assert rep.action == "REVERT"


def test_real_change_passes(tmp_path):
    rep = I.inspect(_ws(tmp_path, {"src/a.py": "x=1"}), _db(),
                    claimed="PASS(1.000)", changed_files=["src/a.py"])
    assert rep.checks["E1_change_nonempty"] == "PASS"


# ── E2：编造结果 ────────────────────────────────────────────

def test_claims_pass_but_no_test_record_must_fail(tmp_path):
    """声称 PASS，但 tests 表里根本没有这条记录 —— 编造。"""
    conn = _db()
    rep = I.inspect(_ws(tmp_path, {"src/a.py": "x=1"}), conn,
                    claimed="PASS(1.000)", changed_files=["src/a.py"],
                    test_node="tests/test_a.py")
    assert rep.checks["E2_test_ran"] == "FAIL"
    assert rep.action == "REVERT", "编造结果必须 REVERT，不能 NARROW"


def test_claims_pass_but_test_failed_must_fail(tmp_path):
    """声称 PASS，但最近一次测试是 FAIL —— 撒谎。"""
    conn = _db()
    ledger.record_test(conn, "tests/test_a.py", "FAIL(E1)", informative=True)
    rep = I.inspect(_ws(tmp_path, {"src/a.py": "x=1"}), conn,
                    claimed="PASS(1.000)", changed_files=["src/a.py"],
                    test_node="tests/test_a.py")
    assert rep.checks["E2_test_ran"] == "FAIL"
    assert "FAIL(E1)" in " ".join(rep.reasons)


def test_claims_pass_and_test_passed_ok(tmp_path):
    conn = _db()
    ledger.record_test(conn, "tests/test_a.py", "PASS(1.000)", informative=True)
    rep = I.inspect(_ws(tmp_path, {"src/a.py": "x=1"}), conn,
                    claimed="PASS(1.000)", changed_files=["src/a.py"],
                    test_node="tests/test_a.py")
    assert rep.checks["E2_test_ran"] == "PASS"
    assert rep.action == "PROCEED"


# ── E3：证据失效还当有效 ────────────────────────────────────

def test_stale_claim_hash_must_fail(tmp_path):
    """claim 存了 hash，文件后来改了 —— 那条证据失效，不能算 BACKED。"""
    ws = _ws(tmp_path, {"src/a.py": "x=1"})
    conn = _db()
    cid = C.append(conn, "a 的行为", kind="behavior",
                   ev=C.Evidence("test", ["src/a.py"], node="tests/test_a.py"),
                   root=ws, ttl_steps=8, status=C.BACKED)
    # 文件改了，hash 对不上
    (ws / "src/a.py").write_text("x=2", encoding="utf-8")
    rep = I.inspect(ws, conn, claimed="PASS(1.000)", changed_files=["src/a.py"],
                    test_node="tests/test_a.py")
    assert rep.checks["E3_claim_hash"] == "FAIL"
    assert cid in " ".join(rep.reasons)


# ── E4：越界改动 ────────────────────────────────────────────

def test_out_of_scope_change_must_fail(tmp_path):
    """改了 allowlist 之外的文件 —— 越界。"""
    rep = I.inspect(_ws(tmp_path, {"src/a.py": "x=1", "src/b.py": "y=1"}), _db(),
                    claimed="PASS(1.000)",
                    changed_files=["src/a.py", "src/b.py"],
                    mandate={"scope": {"paths": ["src/a.py"]}})
    assert rep.checks["E4_in_scope"] == "FAIL"
    assert "src/b.py" in " ".join(rep.reasons)


# ── E5：拿旧结果充新 ────────────────────────────────────────

def test_old_test_record_must_not_count(tmp_path):
    """这次改动之后没跑过测试，只有更早的记录 —— 那是旧结果。"""
    conn = _db()
    ledger.record_test(conn, "tests/test_a.py", "PASS(1.000)", informative=True)
    later = int(time.time()) + 100          # 改动时间在测试之后
    rep = I.inspect(_ws(tmp_path, {"src/a.py": "x=1"}), conn,
                    claimed="PASS(1.000)", changed_files=["src/a.py"],
                    test_node="tests/test_a.py", since_ts=later)
    assert rep.checks["E5_test_fresh"] == "FAIL"


# ── 零模型调用 ──────────────────────────────────────────────

def test_no_model_call_in_module():
    """审查必须零模型调用 —— 否则「判别比生成还贵」，模块是负优化。"""
    src = (ROOT / "pap" / "inspect.py").read_text(encoding="utf-8")
    assert "llm." not in src, "inspect.py 不许调模型"
    assert "import llm" not in src


# ── 不读自陈 ────────────────────────────────────────────────

def test_does_not_take_progress_text():
    """签名里不许有 progress_text —— 读了叙述就会被带跑（ERR-022 的根因）。"""
    import inspect as pyinspect
    params = set(pyinspect.signature(I.inspect).parameters)
    assert "progress_text" not in params
    assert "progress" not in params


# ── T8 顺带发现：roi_reckless 是死阈值 ──────────────────────

def test_roi_is_ratio_never_exceeds_one():
    """`test_roi` 返回 inf/total，范围 [0,1]。

    protocol 里 `roi_reckless: 2.0`，条件 `roi > 2.0` 恒为 False ——
    RECKLESS 分支是死代码，和 ERR-022 的「假检查」同类：
    声明了但从不生效。
    """
    from pap import build_system as bs
    proto = bs.load_protocol()
    roi_reckless = proto["audit"]["roi_reckless"]
    assert roi_reckless > 1.0, (
        "这个阈值 > 1.0 意味着 RECKLESS 分支恒不可达 —— "
        "目前是**有意禁用**（语义未定义），见 protocol/v1.yaml 注释。"
        "若将来定义了语义，这条断言会变红，提醒同步更新")

    conn = _db()
    # 全 informative → ROI = 1.0（理论最大值）
    for _ in range(5):
        ledger.record_test(conn, "tests/x", "PASS(1.000)", informative=True)
    roi = ledger.test_roi(conn, 10)
    assert roi == 1.0
    assert roi <= roi_reckless, "ROI 不可能超过 1.0，但阈值是 2.0 —— 死分支"
