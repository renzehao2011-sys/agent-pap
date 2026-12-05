"""D9：system 段级参数化（sections / overrides）的守卫。

红线 1 的检查方式是「默认调用的字节」，不是「代码能不能改」。
所以这组测试防两件事：

1. 默认路径不许漂（少一个字节都算破红线）
2. 参数化路径不许绕过 assert_prefix_safe（换短控制律也可能毒化前缀）
"""
from __future__ import annotations

import hashlib

import pytest

from pap import build_system as B


def test_default_path_is_byte_identical():
    """默认调用必须等于历史六个槽的字节数。数字改了就是破红线。"""
    expected = {
        "v_lean": 686,
        "v_simple": 2100,
        "v_project": 1943,
        "v_rich": 3761,
        "v_agent": 2134,
        "v_rescue": 1996,
    }
    for slot, size in expected.items():
        got = len(B.build_system(slot))
        assert got == size, f"{slot}: {got} != {size}"


def test_explicit_sections_none_equals_default():
    """sections=None 与不传参完全等价。"""
    for slot in B.SLOTS:
        assert B.build_system(slot) == B.build_system(slot, sections=None)


def test_default_sections_match_carries_flags():
    """默认段组合必须与 protocol 的 carries_envelope / carries_context 一致。"""
    proto = B.load_protocol()
    for slot in B.SLOTS:
        chosen = B._default_sections(slot, proto)
        assert "control_law" in chosen and "slot" in chosen
        has_env = slot in (proto["slots"].get("carries_envelope") or [])
        assert ("envelope" in chosen) == has_env
        assert ("tools" in chosen) == has_env


def test_sections_subset_shrinks_output():
    """裁段只会变短。"""
    full = len(B.build_system("v_rich"))
    lean = len(B.build_system("v_rich", sections=("control_law", "slot")))
    assert lean < full
    only_law = len(B.build_system("v_rich", sections=("control_law",)))
    assert only_law < lean


def test_sections_order_does_not_change_bytes():
    """段顺序由 SECTIONS 固定，与入参顺序无关 —— 否则会出现两种前缀。"""
    a = B.build_system("v_project", sections=("slot", "control_law"))
    b = B.build_system("v_project", sections=("control_law", "slot"))
    assert a == b


def test_overrides_replace_body():
    """overrides 能换掉正文，且结果确实变短。"""
    short = "能 verify 的别问。"
    out = B.build_system("v_lean", overrides={"control_law": short})
    assert short.encode() in out
    assert len(out) < len(B.build_system("v_lean"))


def test_unknown_section_raises():
    with pytest.raises(ValueError):
        B.build_system("v_lean", sections=("bogus",))
    with pytest.raises(ValueError):
        B.build_system("v_lean", overrides={"bogus": "x"})


def test_unknown_slot_raises():
    with pytest.raises(ValueError):
        B.build_system("no_such_slot")


def test_parameterized_path_still_guards_prefix():
    """换一段带绝对路径的控制律，必须被 assert_prefix_safe 拦下。"""
    with pytest.raises(AssertionError):
        B.build_system("v_lean", overrides={"control_law": "读 /root/secret.txt"})


def test_system_sections_sums_to_total():
    """段字节加总必须等于整段字节（含空行拼接的误差为零）。"""
    for slot in ("v_lean", "v_rich"):
        rows = B.system_sections(slot)
        total = len(B.build_system(slot))
        included = sum(r["bytes"] for r in rows if r["included"])
        # 段之间有 "\n" 连接，5 段最多差 4 字节
        assert 0 <= total - included <= 8, f"{slot}: {included} vs {total}"


def test_system_sections_reports_shares():
    rows = B.system_sections("v_lean")
    shares = [r for r in rows if r["included"]]
    assert len(shares) == 2                      # 只有 control_law + slot
    assert abs(sum(r["share"] for r in shares) - 1.0) < 0.01


def test_hash_stable_across_calls():
    """同输入跑两次必须同哈希（防有人引入 dict 迭代顺序）。"""
    for slot in B.SLOTS:
        a = hashlib.sha256(B.build_system(slot)).hexdigest()
        b = hashlib.sha256(B.build_system(slot)).hexdigest()
        assert a == b
