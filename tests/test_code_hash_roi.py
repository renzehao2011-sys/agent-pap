"""T18：ROI 低到底是「测试无效」还是「重复验证」。

核心：两者都是 roi=0，但一个该报警、一个不该。
分得开的唯一依据是「代码有没有变」——即 tests.code_hash 是否出现过两个以上的值。

**反面样本必须红**：如果这个模块写错成「永远返回 True」，
那 ROI 低永远报警 = 回到 T8 的老问题（标定一个语义混淆的指标）。
"""
import pathlib
import sys
import tempfile

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from pap import ledger, store


def _db() -> "store.sqlite3.Connection":
    p = pathlib.Path(tempfile.mkdtemp()) / "t.db"
    conn = store.connect(p)
    store.bump(conn, 1)
    return conn


def _rec(conn, informative: bool, code_hash):
    ledger.record_test(conn, "tests/test_x.py", "PASS(1.0)", informative, code_hash=code_hash)


def test_code_changing_true_when_two_hashes():
    """代码在变（两个不同 hash）→ True。"""
    c = _db()
    _rec(c, False, "aaa")
    _rec(c, False, "bbb")
    assert ledger.code_changing(c, 10) is True


def test_code_changing_false_when_same_hash():
    """重复测同一份代码（同一个 hash）→ False。这才是「重复验证」。"""
    c = _db()
    _rec(c, False, "aaa")
    _rec(c, False, "aaa")
    _rec(c, False, "aaa")
    assert ledger.code_changing(c, 10) is False


def test_code_changing_none_without_hash():
    """老数据没有 code_hash → None（判不了）。**不能返回 False** ——
    那会把「不知道」当成「没变」，ROI 低的真问题被静默放过。"""
    c = _db()
    _rec(c, False, None)
    _rec(c, False, None)
    assert ledger.code_changing(c, 10) is None


def test_code_changing_none_on_empty():
    c = _db()
    assert ledger.code_changing(c, 10) is None


def test_none_is_not_false():
    """显式守住三态：None 不等于 False。"""
    c = _db()
    _rec(c, False, None)
    r = ledger.code_changing(c, 10)
    assert r is not False
    assert r is None


def test_hash_column_exists():
    c = _db()
    cols = {r["name"] for r in c.execute("PRAGMA table_info(tests)")}
    assert "code_hash" in cols


def test_migration_adds_column_to_old_db():
    """老库（没有 code_hash 列）连上时要自动补列，不能报错。"""
    p = pathlib.Path(tempfile.mkdtemp()) / "old.db"
    import sqlite3
    raw = sqlite3.connect(p)
    raw.execute("CREATE TABLE tests(id INTEGER PRIMARY KEY, ts INTEGER, node TEXT,"
                " verdict TEXT, informative INTEGER, step INTEGER, run_id INTEGER)")
    raw.execute("INSERT INTO tests(ts,node,verdict,informative,step) VALUES(1,'n','P',0,0)")
    raw.commit()
    raw.close()

    c = store.connect(p)
    cols = {r["name"] for r in c.execute("PRAGMA table_info(tests)")}
    assert "code_hash" in cols
    # 旧行的 code_hash 是 NULL —— 表示「没记过」，不是「没变」
    assert c.execute("SELECT COUNT(*) c FROM tests WHERE code_hash IS NULL").fetchone()["c"] == 1


def test_two_different_informative_same_hash_is_repeated_verification():
    """典型场景：同一份代码，一次 FAIL 一次 PASS（informative=1），
    但 hash 没变 —— 那是同一份代码的两次测量，不是「在推进」。"""
    c = _db()
    _rec(c, False, "aaa")
    _rec(c, True, "aaa")
    assert ledger.code_changing(c, 10) is False
