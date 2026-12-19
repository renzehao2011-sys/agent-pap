"""REQUIREMENTS.md 的编号锚点（T9）。

A1/A2 这样的编号是需求条目的稳定锚点：`claims` 的 answer 证据只绑一段，
而不是整份 REQUIREMENTS.md。这样改 A4 不会把 A3 的答案降级。
"""
from __future__ import annotations

import re

_HEADING = re.compile(r"^(#{1,6})\s+(.*)$")
_ANCHOR = re.compile(r"^\[?(A\d+)\]?(?=\s|[:：\-–—]|$)")


def anchors(text: str) -> list[str]:
    """按文件顺序返回编号（A1、A2…）；重复编号只保留第一次。"""
    out: list[str] = []
    seen: set[str] = set()
    for line in text.splitlines():
        m = _HEADING.match(line)
        if not m:
            continue
        a = _ANCHOR.match(m.group(2).strip())
        if a and a.group(1) not in seen:
            seen.add(a.group(1))
            out.append(a.group(1))
    return out


def section(text: str, anchor: str) -> str | None:
    """返回编号所在标题及其正文，止于下一个同级/更高级标题。"""
    anchor = anchor.lstrip("#").strip()
    lines = text.splitlines(keepends=True)
    start = -1
    level = 0
    for i, line in enumerate(lines):
        m = _HEADING.match(line.rstrip("\r\n"))
        if not m:
            continue
        heading_level = len(m.group(1))
        a = _ANCHOR.match(m.group(2).strip())
        if start < 0:
            if a and a.group(1) == anchor:
                start, level = i, heading_level
            continue
        if heading_level <= level:
            return "".join(lines[start:i])
    return "".join(lines[start:]) if start >= 0 else None
