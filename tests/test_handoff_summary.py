"""T22：TODO handoff 注释 -> 会话迁移摘要。"""
from __future__ import annotations

import pytest

from tools import handoff_summary as H


SAMPLE = """# 待做

<!-- handoff
step: step-a
progress: 第一步已落盘
decision: 核心放 L2
why: 低层允许依赖低层，不许反向
pitfall: 旧实现会静默丢新摘要
constraint: 原文只追加，不能删
-->

<!-- handoff
step: step-b
progress: 第二步待做
decision: 信号由 L4 计算
why: L2 不能直接 import L3
pitfall: 无
constraint: pinned 条目永不回收
-->
"""


def test_parse_and_render_one_step():
    notes = H.parse_notes(SAMPLE)
    assert [n.step for n in notes] == ["step-a", "step-b"]
    one = H.select(notes, "step-a")
    text = H.render_summary(one, source="docs/TODO.md",
                            generated_at="2026-12-19", topic="T22")
    assert text.startswith("# 迁移摘要：T22")
    for heading in ("当前进度到哪了", "关键设计决策和原因",
                    "为什么这么解", "踩坑记录", "下一步的隐含约束"):
        assert heading in text
    assert "核心放 L2" in text
    assert "step-b" not in text


def test_render_multiple_steps_without_filter():
    text = H.render_summary(H.parse_notes(SAMPLE), source="TODO")
    assert "## step-a" in text and "## step-b" in text
    assert "当前进度到哪了" in text
    assert "第二步待做" in text


def test_missing_required_field_fails_loud():
    bad = SAMPLE.replace("pitfall: 旧实现会静默丢新摘要\n", "")
    with pytest.raises(H.HandoffFormatError, match="pitfall"):
        H.parse_notes(bad)


def test_unknown_or_empty_field_fails_loud():
    with pytest.raises(H.HandoffFormatError, match="未知字段"):
        H.parse_notes("<!-- handoff\nstep: s\nprogress: x\n"
                      "decision: x\nwhy: x\npitfall: x\nconstraint: x\n"
                      "nonsense: x\n-->")
    with pytest.raises(H.HandoffFormatError, match="decision"):
        H.parse_notes(SAMPLE.replace("decision: 核心放 L2\n", "decision: \n"))


def test_inline_example_is_not_a_handoff_block():
    text = "行内示例：写 `<!-- handoff ... -->` 不是注释块。\n\n" + SAMPLE
    notes = H.parse_notes(text)
    assert len(notes) == 2


def test_cli_writes_file(tmp_path):
    todo = tmp_path / "TODO.md"
    todo.write_text(SAMPLE, encoding="utf-8")
    out = tmp_path / "handoff" / "summary.md"
    assert H.main(["--file", str(todo), "--step", "step-b",
                   "--out", str(out), "--date", "2026-12-19"]) == 0
    text = out.read_text(encoding="utf-8")
    assert "第二步待做" in text
    assert "第一步已落盘" not in text
    assert out.exists()
