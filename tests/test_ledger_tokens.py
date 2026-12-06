"""D19 反向验证：门禁必须在真的全零时变红。

门禁亮绿灯不算通过 —— 必须证明它在该红的时候红。
"""
import pathlib
import sqlite3
import sys
import tempfile

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))

from tools import check_ledger_tokens as chk

SCHEMA = """
CREATE TABLE runs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    kind TEXT, note TEXT, tokens_in INTEGER, tokens_out INTEGER
)
"""


def _db(rows) -> pathlib.Path:
    tmp = pathlib.Path(tempfile.mkdtemp()) / "t.db"
    c = sqlite3.connect(tmp)
    c.execute(SCHEMA)
    c.executemany("INSERT INTO runs(kind,note,tokens_in,tokens_out) VALUES(?,?,?,?)", rows)
    c.commit()
    c.close()
    return tmp


def test_no_db_passes():
    """没跑过任何东西，不该报错。"""
    assert chk.check(pathlib.Path("/tmp/does-not-exist-xyz.db")) == []


def test_healthy_data_passes():
    db = _db([("golden", "g1", 100, 200), ("golden", "g2", 50, 80)])
    assert chk.check(db) == []


def test_all_zero_golden_fails():
    """核心反向验证：golden 全零必须报错。"""
    db = _db([("golden", "g1", 100, 0), ("golden", "g2", 50, 0)])
    bad = chk.check(db)
    assert len(bad) == 1
    assert "golden" in bad[0]
    assert "ERR-023" in bad[0]


def test_no_model_kinds_tolerate_zero():
    """audit/demo/compile/handoff 不调模型，0 是诚实的。"""
    db = _db([("audit", "a", 0, 0), ("demo", "d", 0, 0), ("compile", "c", 0, 0)])
    assert chk.check(db) == []


def test_partial_zero_warns():
    """一半以上是 0 要报（部分链路漏记）。"""
    db = _db([("exec", "1", 0, 0), ("exec", "2", 0, 0), ("exec", "3", 0, 100)])
    bad = chk.check(db)
    assert len(bad) == 1
    assert "超过一半" in bad[0]


def test_exactly_half_does_not_warn():
    """正好一半有 token → 不报（阈值是「超过一半」）。"""
    db = _db([("exec", "1", 0, 0), ("exec", "2", 0, 100)])
    assert chk.check(db) == []


def test_unknown_kind_requires_tokens():
    """新增 kind 默认要求 >0 —— 逼人显式声明。"""
    db = _db([("newkind", "x", 0, 0)])
    assert len(chk.check(db)) == 1
