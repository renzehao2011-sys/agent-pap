"""lint_numbers 的两类检查。

为什么需要测试：这个 lint 是「人靠自觉挡不住」的产物——
它自己退化成安慰剂，就没有第二道防线了（ERR-017 / AI-PAT-007 的形状）。

两类：
1. 数字必须带口径（ERR-002/003/014）
2. **否定式结论必须带样本边界**（ERR-020 / AI-PAT-002 第四实例）
"""
from __future__ import annotations

import pathlib
import sys

import pytest

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))

import lint_numbers as LN          # noqa: E402


def _write(tmp_path: pathlib.Path, text: str) -> pathlib.Path:
    p = tmp_path / "doc.md"
    p.write_text(text, encoding="utf-8")
    return p


# ── 第一类：数字口径 ─────────────────────────────

def test_bare_percentage_is_flagged(tmp_path):
    p = _write(tmp_path, "首次通过率是 65%。\n")
    assert LN.check(p)


def test_percentage_with_n_passes(tmp_path):
    p = _write(tmp_path, "首次通过率是 65%，n=20。\n")
    assert not LN.check(p)


def test_percentage_with_fraction_passes(tmp_path):
    p = _write(tmp_path, "PASS 率是 3/6 = 50%。\n")
    assert not LN.check(p)


# ── 第二类：否定结论要有样本 ─────────────────────

def test_bare_negation_is_flagged(tmp_path):
    """ERR-020 的形状：只说「测不出来」，不说在几个样本上。"""
    p = _write(tmp_path, "| 参数 | **测不出来**，维持默认 |\n")
    bad = LN.check_negation(p)
    assert len(bad) == 1 and bad[0][1] == "测不出来"


def test_negation_with_sample_passes(tmp_path):
    p = _write(tmp_path, "| 参数 | **测不出来**，同配置 6 次跑 3/6 |\n")
    assert not LN.check_negation(p)


def test_negation_with_golden_count_passes(tmp_path):
    p = _write(tmp_path, "**不敏感**：4 个文件全部落在同一区间。\n")
    assert not LN.check_negation(p)


def test_heading_negation_is_skipped(tmp_path):
    """标题行允许：样本在下面正文里。"""
    p = _write(tmp_path, "### 结论：**测不出来**\n\n正文有样本 n=6。\n")
    assert not LN.check_negation(p)


def test_negation_paragraph_scope(tmp_path):
    """同段落内给了样本就算交代过，不必同行。"""
    p = _write(tmp_path, "**测不出来**。\n这次用了 6 次采样。\n\n下一段。\n")
    assert not LN.check_negation(p)


def test_negation_blank_line_breaks_scope(tmp_path):
    """空行之后不算同段落——否则随便隔一行就能绕过。"""
    p = _write(tmp_path, "**测不出来**。\n\n另起一段说别的 6 次采样。\n")
    assert LN.check_negation(p)


def test_ditto_row_inherits_previous(tmp_path):
    """表格里的「同上」继承上一行的口径。"""
    p = _write(tmp_path, "| a | **测不出来**（T8b），6 次 |\n| b | **测不出来**（T8b），同上 |\n")
    assert not LN.check_negation(p)


def test_ignore_block_skips_both_checks(tmp_path):
    p = _write(tmp_path,
               "<!-- lint:ignore-start -->\n通过率 65%\n**测不出来**\n<!-- lint:ignore-end -->\n")
    assert not LN.check(p)
    assert not LN.check_negation(p)


# ── 守卫：真实仓库要绿 ──────────────────────────

def test_repo_docs_are_clean():
    """仓库自己的四个目标文件必须过。红了就是文档退步了。"""
    problems = []
    for name in LN.TARGETS:
        f = ROOT / name
        if not f.exists():
            continue
        problems += [(name, x) for x in LN.check(f)]
        problems += [(name, x) for x in LN.check_negation(f)]
    assert not problems, problems


def test_negation_rule_can_actually_fail():
    """装置自检：规则必须能红。

    用一段确定的违规文本喂进 check_negation，断言它确实报错。
    这条防的是「正则写错 → 永远匹配不到 → 永远绿」。
    """
    import tempfile
    with tempfile.NamedTemporaryFile("w", suffix=".md", delete=False) as fh:
        fh.write("| x | **测不出来** |\n")
        path = pathlib.Path(fh.name)
    try:
        assert LN.check_negation(path), "否定式检查没触发——正则或作用域逻辑坏了"
    finally:
        path.unlink()
