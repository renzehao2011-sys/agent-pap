"""lint_todo 的反向验证：状态不一致必须报出来。"""
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from tools import lint_todo


def test_current_todo_is_consistent():
    assert lint_todo.check() == []


def test_detects_inconsistent_state():
    text = (
        "| **D19** | 记账门禁 | 做 |\n"
        "| **D19** ✅ | ~~记账门禁~~ 已完成 | 做了 |\n"
    )
    bad = lint_todo.check(text)
    assert len(bad) == 1
    assert "D19" in bad[0]


def test_consistent_done_ok():
    text = "| **D19** ✅ | x |\n| **D19** ✅ | y |\n"
    assert lint_todo.check(text) == []


def test_consistent_todo_ok():
    text = "| **D19** | x |\n| **D19** | y |\n"
    assert lint_todo.check(text) == []


def test_todo_items_excludes_done():
    text = "| **D19** ✅ | x |\n| **D20** | y |\n"
    assert lint_todo.todo_items(text) == ["D20"]


def test_er_prefix_is_tracked():
    """E-R 也是待办条目，状态不一致时必须能被抓到。"""
    text = "| **E-R** ✅ | x |\n| **E-R** | y |\n"
    bad = lint_todo.check(text)
    assert len(bad) == 1 and "E-R" in bad[0]
