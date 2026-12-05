"""档位机制必须挡住危险动作，且红线在任何档位都不放行。"""
import importlib
import os

import pytest

from pap import profile


def _reload(monkeypatch, value):
    monkeypatch.setenv("PAP_PROFILE", value)
    return importlib.reload(profile)


def test_default_is_conservative(monkeypatch):
    monkeypatch.delenv("PAP_PROFILE", raising=False)
    p = importlib.reload(profile)
    assert p.current() == "conservative"
    assert p.is_conservative()


def test_conservative_blocks_risky(monkeypatch):
    p = _reload(monkeypatch, "conservative")
    for action in p.RISKY_ACTIONS:
        assert not p.allow(action), action
    assert not p.allow("auto_trim_context")


def test_standard_allows_non_redline(monkeypatch):
    p = _reload(monkeypatch, "standard")
    assert p.allow("auto_trim_context")
    assert p.allow("auto_remove_tools")


def test_red_lines_never_allowed(monkeypatch):
    """红线在任何档位都不放行——这是天花板。"""
    for prof in ("conservative", "standard"):
        p = _reload(monkeypatch, prof)
        for action in p.RED_LINES:
            assert not p.allow(action), f"{prof} 放行了红线 {action}"
        with pytest.raises(p.Violation, match="红线"):
            p.require("self_grade_pass")


def test_unregistered_action_denied(monkeypatch):
    """未登记的动作默认禁止——默认放行是静默扩散的来源。"""
    p = _reload(monkeypatch, "standard")
    assert not p.allow("some_new_dangerous_thing")
    with pytest.raises(p.Violation, match="未登记"):
        p.require("some_new_dangerous_thing")


def test_require_raises_with_reason(monkeypatch):
    p = _reload(monkeypatch, "conservative")
    with pytest.raises(p.Violation, match="需要标准档"):
        p.require("auto_remove_tools")


def test_describe(monkeypatch):
    p = _reload(monkeypatch, "conservative")
    assert "保守档" in p.describe()
    p = _reload(monkeypatch, "standard")
    assert "标准档" in p.describe()


def teardown_module(module):
    """恢复默认档位，避免影响其他测试。"""
    os.environ.pop("PAP_PROFILE", None)
    importlib.reload(profile)
