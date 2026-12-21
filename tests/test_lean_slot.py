"""v_lean 的防护：不带信封、默认生效。

早期 fix_probe（单轮，每变体 n=3）：v_simple 2100B 0/3，去 ENVELOPE/TOOLS
的 705B 档 2/3~3/3（同字节条件的差异是模型波动）；当前 686B v_lean 不在该批
条件里，真实 runner 对照见 docs/EARLY_OPTIMIZATION_AUDIT.md。
"""
from __future__ import annotations

from pap import build_system as bs


def test_default_slot_is_lean():
    assert bs.build_system() == bs.build_system("v_lean")


def test_lean_has_no_envelope_or_tools():
    s = bs.build_system("v_lean").decode("utf-8")
    assert "# ENVELOPE" not in s
    assert "# TOOLS" not in s
    assert "# CONTROL LAW" in s and "# SYSTEM SLOT: v_lean" in s


def test_lean_is_small():
    """686B 是当前冻结档；涨到 1.4KB 以上就该怀疑信封段又混进来了。"""
    assert len(bs.build_system("v_lean")) < 1000


def test_carries_envelope_slots_do_have_envelope():
    proto = bs.load_protocol()
    for slot in proto["slots"]["carries_envelope"]:
        body = bs.build_system(slot).decode("utf-8")
        assert "# ENVELOPE" in body, slot
        assert "# TOOLS" in body, slot


def test_lean_still_carries_control_law():
    """控制律是不可让步的那部分，瘦身也不许丢。"""
    body = bs.build_system("v_lean").decode("utf-8")
    assert "能 verify 的，别问" in body
    assert "没有 verify 返回结构化 PASS" in body
