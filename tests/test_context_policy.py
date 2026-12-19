"""T7 跨模块信号：claims / progress / audit 决定保留与降权。"""
from __future__ import annotations

from types import SimpleNamespace

from pap import claims as C
from pap import context_policy as CP
from pap import store
from pap.context import ContextArchive


def _conn():
    conn = store.connect(":memory:")
    store.bump(conn, 10)
    rows = [
        ("c_001", 1, "behavior", C.BACKED, "h1", 10, '["src/a.py"]'),
        ("c_002", 1, "behavior", C.STALE, "h2", 10, '["src/b.py"]'),
        ("c_003", 1, "behavior", C.UNBACKED, "", 5, '["src/c.py"]'),
    ]
    for cid, st, kind, status, h, ttl, files in rows:
        conn.execute(
            "INSERT INTO claims(id,ts,step,claim,kind,status,hash,ttl_steps,files) "
            "VALUES(?,?,?,?,?,?,?,?,?)",
            (cid, 1, st, f"claim {cid}", kind, status, h, ttl, files))
    conn.commit()
    return conn


PROGRESS = """# P: qfp
G: 修 coupon
DONE:
- c_001 ✓ 门槛券 hash:h1
NOW: c_001 继续
NEXT:
- (空)
BLOCK: 无
DEBT: 无
CUT:
- legacy
"""


def test_stale_and_due_claims_are_pinned_and_active_boosted():
    conn = _conn()
    verdict = SimpleNamespace(checks={"C2_evidence": "PASS", "C3_no_stale": "FAIL"},
                              action="REVERT")
    s = CP.signals_from(conn, PROGRESS, verdict)
    assert {"c_002", "src/b.py"} <= s.pin
    assert {"c_003", "src/c.py"} <= s.pin
    assert s.boost["c_001"] == 10
    assert s.boost["src/a.py"] == 5
    assert "legacy" in s.cut_terms
    assert s.protect_tokens == 2 * CP.DEFAULT_PROTECTED_TOKENS


def test_clean_audit_keeps_default_window():
    conn = _conn()
    verdict = SimpleNamespace(checks={k: "PASS" for k in (
        "C1_goal_live", "C2_evidence", "C3_no_stale", "C4_unbacked_ttl",
        "C5_single_next", "C6_test_roi", "C7_cut_respected")},
        action="PROCEED")
    s = CP.signals_from(conn, PROGRESS, verdict)
    assert s.protect_tokens == CP.DEFAULT_PROTECTED_TOKENS


def test_apply_signals_pins_boosts_demotes_and_dedupes():
    conn = _conn()
    verdict = SimpleNamespace(checks={"C3_no_stale": "FAIL"}, action="REVERT")
    signals = CP.signals_from(conn, PROGRESS, verdict)
    a = ContextArchive(protected_tokens=0)
    e_stale = a.add("obs", "STALE RAW", key="src/b.py")
    e_active = a.add("obs", "ACTIVE RAW", key="src/a.py")
    e_cut = a.add("obs", "CUT RAW", key="legacy/c.py")
    e_dup1 = a.add("obs", "DUP", key="x/1.py")
    e_dup2 = a.add("obs", "DUP", key="x/2.py")
    CP.apply_signals(a, signals)
    assert a.entry(e_stale).pinned
    assert a.entry(e_active).importance >= 5
    assert a.entry(e_cut).importance < 0
    assert a.entry(e_dup1).state == "dropped"
    assert a.entry(e_dup2).state == "live"
    assert a.protected_tokens == 2 * CP.DEFAULT_PROTECTED_TOKENS
