"""版本号唯一性：`pap.__version__` 必须和 CHANGELOG 最新**已发布**版本一致。

为什么需要：`config.check_compat()` 靠 `__version__` 判断 Heavy 产物是否适配。
两处维护版本号必然漂移，漂移后兼容检查就失效了——
而它是「参数为什么不如预期」的唯一线索。

## 为什么跳过 [Unreleased]

`[Unreleased] · 将发 v1.7.0` 描述的是**下一个**版本，而 `__version__` 是
**当前已发布**的版本。两者本来就不该相等。

旧实现靠「Unreleased 写当前版本号」蒙对（v1.5.x 时期恰好如此），
一旦 Unreleased 提前写成下个版本就误报。这不是检查该有的形状。
"""
from __future__ import annotations

import pathlib
import re
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from pap import __version__  # noqa: E402

#: 只认 `## [vX.Y.Z]` 形式的已发布段，不认 `## [Unreleased]`
RELEASED = re.compile(r"^##\s*\[v(\d+\.\d+\.\d+)\]", re.M)


def _released_versions() -> list[str]:
    text = (ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
    return RELEASED.findall(text)


def test_version_matches_changelog():
    vers = _released_versions()
    assert vers, "CHANGELOG 里找不到任何已发布版本段"
    assert vers[0] == __version__, (
        f"CHANGELOG 最新已发布版本是 {vers[0]}，pap.__version__ 是 {__version__}；"
        f"两处必须同步，否则 config.check_compat() 的兼容判断会失效")


def test_released_versions_descending():
    """已发布版本必须按新到旧排列（否则「最新」取错了）。"""
    vers = _released_versions()
    def key(v):
        return tuple(int(x) for x in v.split("."))
    for a, b in zip(vers, vers[1:]):
        assert key(a) >= key(b), f"{a} 不应排在 {b} 前面"


def test_unreleased_not_used_as_current():
    """反向：把 Unreleased 的「将发」号改成别的，不影响判定。"""
    text = (ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
    assert "Unreleased" in text, "CHANGELOG 应当有 Unreleased 段"
    # 正则不应从 Unreleased 行抓到号
    m = RELEASED.search("## [Unreleased] · 将发 v9.9.9\n")
    assert m is None
