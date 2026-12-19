"""lint_golden 的反向验证：坏金标必须被拦住。

`tools/lint_golden.py` 管静态设计约束 + 新金标的参考解验证。
这些测试故意注入坏样本，确保每条规则都能变红。
"""
from __future__ import annotations

import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from tools import lint_golden as L

BASE = "def f():\n    return 2\n"
TEST = "from a import f\n\ndef test_t():\n    assert f() == 1\n"


def _case(**over):
    case = {
        "id": "g99_demo",
        "level": "L1",
        "task": "修 src/a.py 的 f",
        "base": {"src/a.py": BASE},
        "test": TEST,
        "source": "new",
    }
    case.update(over)
    return case


def test_current_cases_pass():
    assert L.check() == []


def test_missing_required_field_is_rejected():
    case = _case()
    del case["source"]
    bad = L.case_errors(case, legacy_ids=set())
    assert any("source" in e for e in bad)


def test_test_without_assert_or_call_is_rejected():
    no_assert = _case(test="from a import f\n\ndef test_t():\n    f()\n")
    assert any("assert" in e for e in L.case_errors(no_assert, legacy_ids=set()))
    no_call = _case(test="from a import f\n\ndef test_t():\n    assert 1 == 2\n")
    assert any("调用" in e for e in L.case_errors(no_call, legacy_ids=set()))


def test_tautology_and_skip_are_rejected():
    taut = _case(test="from a import f\n\ndef test_t():\n    assert " + "True\n")
    assert any("恒真" in e for e in L.case_errors(taut, legacy_ids=set()))
    skip = _case(test="from a import f\n\ndef test_t():\n    pytest.skip('x')\n    assert f() == 1\n")
    assert any("skip" in e for e in L.case_errors(skip, legacy_ids=set()))


def test_determinism_import_is_rejected():
    time_test = _case(test=(
        "from a import f\nimport time\n\ndef test_t():\n    assert f() == 1\n"))
    assert any("非确定性" in e for e in L.case_errors(time_test, legacy_ids=set()))


def test_base_or_reference_cannot_touch_tests():
    base_case = _case(base={"src/a.py": BASE, "tests/test_x.py": "def test_x(): pass\n"})
    assert any("tests/" in e for e in L.case_errors(base_case, legacy_ids=set()))
    ref_case = _case(reference={"tests/test_case.py": "def test_t(): pass\n"})
    assert any("tests/" in e for e in L.case_errors(ref_case, legacy_ids=set()))


def test_new_case_requires_reference_but_legacy_is_exempt():
    assert any("reference" in e for e in L.case_errors(_case(), legacy_ids=set()))
    assert L.case_errors(_case(), legacy_ids={"g99_demo"}) == []


def test_reference_must_actually_pass():
    good = _case(reference={"src/a.py": "def f():\n    return 1\n"})
    assert L.check_reference(good) == []
    bad = _case(reference={"src/a.py": "def f():\n    return 3\n"})
    assert L.check_reference(bad), "参考解后测试仍失败，必须报错"
