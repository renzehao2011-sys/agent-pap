"""T11 调参页面的测试：页面内容必须与代码默认值同步。"""
from __future__ import annotations

import pathlib
import re
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tools"))

import params_page as pp  # noqa: E402


def test_all_overridable_keys_have_spec():
    """config.OVERRIDABLE 里的每个键，页面都要能调 —— 否则改了一个见不到的参数。"""
    from pap import config
    missing = set(config.OVERRIDABLE) - set(pp.SPEC)
    assert not missing, f"这些可覆盖参数没进调参页面：{sorted(missing)}"


def test_spec_has_no_unknown_keys():
    """页面上的键都必须真的能被 config 接受 —— 否则填了也没用（静默失效）。"""
    from pap import config
    extra = set(pp.SPEC) - set(config.OVERRIDABLE)
    assert not extra, f"页面里有 config 不认识的键：{sorted(extra)}"


def test_defaults_come_from_code_not_hardcoded():
    """默认值必须实时读模块常量。写死会让页面与代码默认值漂移。"""
    from pap import executor
    assert pp.SPEC["ANCHOR_MIN_LINES"][0] == executor.ANCHOR_MIN_LINES


def test_render_contains_every_param():
    h = pp.render()
    for k in pp.SPEC:
        assert f'name="{k}"' in h, f"渲染结果里没有 {k}"
    assert "__version__" not in h or "light_version" in h


def test_render_is_valid_ish_html():
    """粗检：标签闭合、体积合理。不引第三方解析库。"""
    h = pp.render()
    assert h.startswith("<!doctype html>")
    assert h.rstrip().endswith("</html>")
    assert len(h) < 20000, "页面过大，手机打开会慢"
