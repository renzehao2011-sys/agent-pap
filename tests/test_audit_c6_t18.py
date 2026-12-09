"""T18：C6 判据的三种情况必须分得开。

roi 低时：
  代码在变 (True)  → ANXIETY（测试无效）
  代码没变 (False) → PASS（重复验证，正常）
  判不了  (None)  → ANXIETY + 标注原因（退回旧行为，但说清楚为什么）
"""
import pathlib
import sys
import tempfile

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from pap import audit, ledger, store

PROG = "G: 做 X\nD:\n- a\nC2: EMPTY\nNOW: 等\n"


def _db_with(hashes: list, informative=0):
    p = pathlib.Path(tempfile.mkdtemp()) / "t.db"
    conn = store.connect(p)
    store.bump(conn, 1)
    for h in hashes:
        ledger.record_test(conn, "tests/test_x.py", "PASS(1.0)", bool(informative), code_hash=h)
    return conn


def _c6(conn) -> tuple[str, list[str]]:
    v = audit.self_audit(PROG, conn, "")
    return v.checks.get("C6_test_roi"), v.reasons


def test_low_roi_with_changing_code_is_anxiety():
    conn = _db_with(["aaa", "bbb"], informative=0)
    c6, reasons = _c6(conn)
    assert c6 == "ANXIETY"
    assert any("代码在变" in r for r in reasons)


def test_low_roi_with_stable_code_is_pass():
    """这是 T18 的核心改进：同样 roi=0，代码没变就不该报警。"""
    conn = _db_with(["aaa", "aaa", "aaa"], informative=0)
    c6, reasons = _c6(conn)
    assert c6 == "PASS"
    assert any("重复验证" in r for r in reasons)


def test_low_roi_without_hash_falls_back_but_says_why():
    """判不了时退回旧行为（报警），但原因必须写清楚 ——
    否则下次有人会以为这是「测试无效」的确证。"""
    conn = _db_with([None, None], informative=0)
    c6, reasons = _c6(conn)
    assert c6 == "ANXIETY"
    assert any("判不了" in r or "code_hash" in r for r in reasons)


def test_high_roi_unaffected():
    """roi 高时不该受 T18 影响。"""
    conn = _db_with(["aaa", "bbb"], informative=1)
    c6, _ = _c6(conn)
    assert c6 == "PASS"


def test_no_data_is_na():
    p = pathlib.Path(tempfile.mkdtemp()) / "t.db"
    conn = store.connect(p)
    c6, _ = _c6(conn)
    assert c6 == "N/A"
