"""版本号唯一性：`pap.__version__` 必须和 CHANGELOG 最新版本一致。

为什么需要：`config.check_compat()` 靠 `__version__` 判断 Heavy 产物是否适配。
两处维护版本号必然漂移，漂移后兼容检查就失效了——
而它是「参数为什么不如预期」的唯一线索。
"""
from __future__ import annotations

import pathlib
import re
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from pap import __version__  # noqa: E402


def _changelog_versions() -> list[str]:
    """CHANGELOG 里出现过的版本号，按出现顺序（Unreleased 在最前时取它的目标版本）。"""
    text = (ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
    return re.findall(r"##\s*\[(?:Unreleased\]\s*·\s*将发\s*)?v?([\d.]+)", text)


def test_version_matches_changelog():
    vers = _changelog_versions()
    assert vers, "CHANGELOG 里找不到任何版本号"
    assert vers[0] == __version__, (
        f"CHANGELOG 最新是 {vers[0]}，pap.__version__ 是 {__version__}；"
        f"两处必须同步，否则 config.check_compat() 的兼容判断会失效")
