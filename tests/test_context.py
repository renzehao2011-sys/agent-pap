"""T7 上下文核心：原文可回溯、保护窗口、预算选择。"""
from __future__ import annotations

import pytest

from pap import code_anchors
from pap.context import (
    ContextArchive, Compartment, TIERS, estimate_tokens,
    observation_levels, render_baseline, render_compartment, select_tier,
)


def _comp(cid: int, created: int, importance: int = 50,
          tiers: dict | None = None) -> Compartment:
    tiers = tiers or {t: f"C{cid}-{t}" for t in TIERS}
    return Compartment(id=cid, covered=(cid,), tiers=tiers,
                       importance=importance, created=created)


def test_expand_roundtrip_and_pointer():
    a = ContextArchive()
    raw = "def f():\n    return 1\n"
    eid = a.add("observation", raw, key="src/a.py")
    assert a.expand(eid) == raw
    assert a.expand(str(eid)) == raw
    assert a.expand(a.pointer(eid)) == raw
    assert a.expand(f"E{eid}") == raw
    assert a.entry(eid).key == "src/a.py"
    with pytest.raises(KeyError):
        a.expand(999)


def test_drop_protects_recent_and_keeps_raw():
    a = ContextArchive(protected_tokens=3)
    e1 = a.add("x", "A" * 8)       # 2 tokens
    e2 = a.add("x", "B" * 8)       # 2 tokens，最新；与 e1 合计 4 > 3
    assert e2 in a.protected_ids()
    assert e1 not in a.protected_ids()
    assert a.drop([e1, e2]) == [e1]
    assert a.expand(e1) == "A" * 8, "dropped 后原文仍可 expand"
    assert a.entry(e1).state == "dropped"
    assert a.entry(e2).state == "live"


def test_pinned_survives_window_and_drop():
    a = ContextArchive(protected_tokens=0)
    e1 = a.add("x", "old", key="src/a.py")
    e2 = a.add("x", "new", key="src/b.py")
    e3 = a.add("x", "newest", key="src/c.py")
    a.pin([e1])
    assert e1 in a.protected_ids()
    assert e3 in a.protected_ids()
    assert a.drop([e1, e2, e3]) == [e2]
    assert a.expand(e1) == "old"


def test_compartment_expand_keeps_raw_transcript():
    a = ContextArchive()
    e1 = a.add("observation", "RAW-ONE", key="src/a.py")
    e2 = a.add("observation", "RAW-TWO", key="src/b.py")
    cid = a.compact([e1, e2], tiers={t: f"summary-{t}" for t in TIERS},
                    importance=60, created=1)
    assert a.expand(e1) == "RAW-ONE"
    transcript = a.expand(f"§C{cid}§")
    assert "RAW-ONE" in transcript and "RAW-TWO" in transcript
    assert a.entry(e1).state == a.entry(e2).state == "compacted"
    with pytest.raises(ValueError):
        a.compact([e1], tiers={"p1": "only"})


def test_baseline_prefers_new_when_importance_equal():
    comps = [_comp(1, 1, tiers={t: "same words here" for t in TIERS}),
             _comp(2, 2, tiers={t: "same words here" for t in TIERS}),
             _comp(3, 3, tiers={t: "same words here" for t in TIERS})]
    one = render_compartment(comps[0], 0)
    cost = estimate_tokens(one)
    r = render_baseline(comps, budget_tokens=cost * 2, now=0)
    assert r.included == (2, 3), r
    assert r.omitted == (1,), r
    assert "§C1§" in r.text, "被省略的段必须在文本里留指针"
    assert "§C2§" in r.text and "§C3§" in r.text


def test_baseline_uses_p4_before_omitting():
    tiers = {"p1": "X" * 400, "p2": "x", "p3": "x", "p4": "tiny"}
    comp = _comp(1, 0, tiers=tiers)
    full = estimate_tokens(render_compartment(comp, 0))
    r = render_baseline([comp], budget_tokens=full - 1, now=0)
    assert r.included == (1,) and r.omitted == ()
    assert "tiny" in r.text


def test_select_tier_age_and_importance():
    assert select_tier(50, 0) == "p1"
    assert select_tier(50, 3 * 60 * 60_000) == "p3"
    assert select_tier(90, 3 * 60 * 60_000) == "p2"
    assert select_tier(10, 3 * 60 * 60_000) == "p4"


def test_observation_levels_are_four_tiers():
    src = "def f(x):\n    return x + 1\n"
    levels = observation_levels("§E1§", src)
    assert levels.pointer == "§E1§"
    assert "1 函数" in levels.summary
    assert "return x + 1" not in levels.summary
    assert "def f" in levels.anchors and "return x + 1" not in levels.anchors
    assert levels.full == src
    assert levels.anchors == code_anchors.anchors(src)


def test_archive_observation_and_schema_roundtrip():
    a = ContextArchive(protected_tokens=1234)
    levels = a.add_observation("def f():\n    return 1\n", key="src/a.py")
    eid = a.entries()[0].id
    assert levels.pointer == a.pointer(eid)
    cid = a.compact([eid], tiers={t: f"s-{t}" for t in TIERS}, created=0)
    data = a.to_dict()
    b = ContextArchive.from_dict(data)
    assert b.expand(eid) == a.expand(eid)
    assert b.expand(f"§C{cid}§") == a.expand(f"§C{cid}§")
    assert b.protected_tokens == 1234
    with pytest.raises(ValueError):
        ContextArchive.from_dict({**data, "schema_version": 999})


def test_duplicates_are_dropped_but_raw_remains():
    a = ContextArchive(protected_tokens=0)
    e1 = a.add("x", "same")
    e2 = a.add("x", "same")
    dropped = a.drop_duplicates()
    assert dropped == [e1]
    assert a.expand(e1) == "same"
    assert a.entry(e2).state == "live"


def test_select_window_pin_protection_and_omitted():
    a = ContextArchive(protected_tokens=2)
    e1 = a.add("x", "A" * 8)       # 2 tokens
    e2 = a.add("x", "B" * 8)
    e3 = a.add("x", "C" * 8)
    a.pin([e1])
    sel = a.select_window([e1, e2, e3], budget_tokens=2)
    assert e1 in sel.included, "pinned 必须保留"
    assert e3 in sel.included, "最新一条受保护窗口保护"
    assert sel.omitted == (e2,), "放不下的条目必须显式 omitted"
    assert e2 not in sel.protected


def test_select_window_force_includes_dropped_entry():
    a = ContextArchive(protected_tokens=0)
    e1 = a.add("x", "old")
    a.drop([e1], protect=False)
    assert a.expand(e1) == "old"
    sel = a.select_window([e1], budget_tokens=0, force_ids=[e1])
    assert sel.included == (e1,)
    assert sel.omitted == ()


def test_reclaim_queue_keeps_protected_and_round_trips():
    a = ContextArchive(protected_tokens=0)
    e1 = a.add("x", "old")
    e2 = a.add("x", "newest")
    assert a.replace_reclaim_queue([e1, e2]) == (e1, e2)
    assert a.land_reclaim(protected_count=1) == [e1]
    assert a.entry(e1).state == "dropped"
    assert a.entry(e2).state == "live"
    assert a.pending_reclaim == (e2,)
    b = ContextArchive.from_dict(a.to_dict())
    assert b.pending_reclaim == (e2,)
    assert b.expand(e1) == "old"


def test_archive_save_load_survives_crash_window(tmp_path):
    a = ContextArchive(protected_tokens=0)
    e1 = a.add("x", "old")
    e2 = a.add("x", "newest")
    a.replace_reclaim_queue([e1, e2])
    a.land_reclaim(protected_count=1)
    path = tmp_path / "context.json"
    a.save(path)
    assert not (tmp_path / "context.json.tmp").exists()
    b = ContextArchive.load(path)
    assert b.to_dict() == a.to_dict()
    assert b.pending_reclaim == (e2,)
    assert b.expand(e1) == "old"
    path.write_text("{broken", encoding="utf-8")
    with pytest.raises(ValueError, match="读取失败"):
        ContextArchive.load(path)
