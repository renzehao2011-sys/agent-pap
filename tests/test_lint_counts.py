"""lint_counts 的反向验证：数字错了必须红。"""
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from tools import lint_counts


def test_current_docs_consistent():
    assert lint_counts.check() == []


def test_actual_counts_sane():
    """三个实际值都该是正数且量级合理。"""
    assert lint_counts._pytest_count() > 300
    assert lint_counts._golden_count() == 26
    assert lint_counts._gate_count() == 17


def test_history_rows_skipped():
    """| v1.0 | 20 条金标 | 这种历史值不该被当成过期。"""
    assert lint_counts.HIST_ROW.match("| v1.0 | 20 条金标、五步记录 |")
    assert lint_counts.HIST_ROW.match("| **v0.9** | 162 测试 |")


def test_pattern_matches_now_statements():
    """只认「现在状态」的句式，不认「2 条金标判测不出来」这种具体语境。"""
    pats = [p for p, _ in lint_counts.PATTERNS]
    assert any(p.search("已完整（340 测试）") for p in pats)
    assert any(p.search("## 15 道门禁") for p in pats)
    # 具体语境不该匹配
    line = "| 否定结论要样本 | 2 条金标判「测不出来」 |"
    assert not any(p.search(line) for p in pats)
