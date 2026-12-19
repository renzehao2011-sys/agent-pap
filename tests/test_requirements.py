"""T9：REQUIREMENTS.md 的编号锚点解析。"""
from __future__ import annotations

from pap import requirements as R


TEXT = """# 需求

## A1 券叠加
先满减还是先打折。

### 子问题
嵌套内容仍属于 A1。

## A2 手续费
手续费在折扣前收。

## [A3] 退款
余额原路退。
"""


def test_anchors_in_order_and_deduplicated():
    assert R.anchors(TEXT) == ["A1", "A2", "A3"]
    assert R.anchors("## A1 x\n## A1 y\n") == ["A1"]


def test_section_stops_at_next_heading_and_keeps_nested():
    a1 = R.section(TEXT, "A1")
    assert "先满减还是先打折" in a1
    assert "嵌套内容仍属于 A1" in a1
    assert "手续费在折扣前收" not in a1
    four = R.section(TEXT, "#A4")
    assert four is None


def test_hash_text_section_identity_is_stable():
    sec = R.section(TEXT, "A2")
    assert sec is not None and sec.startswith("## A2")
