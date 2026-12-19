"""REQUIREMENTS.md 的编号锚点（T9）。

A1/A2 这样的编号是需求条目的稳定锚点：`claims` 的 answer 证据只绑一段，
而不是整份 REQUIREMENTS.md。这样改 A4 不会把 A3 的答案降级。
"""
from __future__ import annotations

import re

_HEADING = re.compile(r"^(#{1,6})\s+(.*)$")
_ANCHOR = re.compile(r"^\[?(A\d+)\]?(?=\s|[:：\-–—]|$)")
_FIELD = re.compile(r"^\s*-\s*(字段|问题|选项|默认|影响|回答|来源)\s*[:：]\s*(.*?)\s*$")
_NEED = re.compile(r"need\s*:\s*\[([^\]]*)\]", re.I)
_OPTION_SEP = " | "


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


def next_anchor(text: str) -> str:
    nums = [int(a[1:]) for a in anchors(text)]
    return f"A{(max(nums) if nums else 0) + 1}"


def fields(text: str, anchor: str) -> dict | None:
    """解析一个 A<n> 段落；缺失返回 None。"""
    sec = section(text, anchor)
    if sec is None:
        return None
    out: dict = {"options": []}
    for line in sec.splitlines()[1:]:
        m = _FIELD.match(line)
        if not m:
            continue
        key, value = m.group(1), m.group(2).strip()
        if key == "字段":
            out["field"] = value
        elif key == "问题":
            out["question"] = value
        elif key == "选项":
            out["options"] = [x.strip() for x in value.split("|") if x.strip()]
        elif key == "默认":
            out["default"] = value
        elif key == "影响":
            out["impact"] = value
        elif key == "回答":
            out["answer"] = value
        elif key == "来源":
            out["source"] = value
    return out


def add_question(text: str, anchor: str, *, question: str, field: str,
                 options: list[str], default: str, impact: str = "") -> str:
    """若 anchor 不存在则追加一个 open 段；已存在则保留原文件。"""
    if section(text, anchor) is not None:
        return text
    block = (
        f"\n## {anchor}\n"
        f"- 字段：{field}\n"
        f"- 问题：{question}\n"
        f"- 选项：{_OPTION_SEP.join(options)}\n"
        f"- 默认：{default}\n"
        f"- 影响：{impact}\n"
        "- 回答：\n"
        "- 来源：open\n"
    )
    if text and not text.endswith("\n"):
        text += "\n"
    return text + block


def set_answer(text: str, anchor: str, answer: str, source: str) -> str:
    """在指定 A<n> 段里替换「回答 / 来源」两行；保留段内其他内容。"""
    sec = section(text, anchor)
    if sec is None:
        raise KeyError(anchor)
    lines = text.splitlines(keepends=True)
    start = -1
    level = 0
    end = len(lines)
    for i, line in enumerate(lines):
        m = _HEADING.match(line.rstrip("\r\n"))
        if not m:
            continue
        lv = len(m.group(1))
        a = _ANCHOR.match(m.group(2).strip())
        if start < 0:
            if a and a.group(1) == anchor:
                start, level = i, lv
            continue
        if lv <= level:
            end = i
            break
    if start < 0:
        raise KeyError(anchor)
    wanted = {"回答": answer, "来源": source}
    for key, value in list(wanted.items()):
        replaced = False
        for i in range(start + 1, end):
            if re.match(rf"^\s*-\s*{key}\s*[:：]", lines[i]):
                lines[i] = f"- {key}：{value}\n"
                replaced = True
                break
        if not replaced:
            lines.insert(end, f"- {key}：{value}\n")
            end += 1
    return "".join(lines)


def need_refs(text: str) -> list[str]:
    """从任务文本抽 `need: [A1, A3]`；保持首次出现顺序。"""
    out: list[str] = []
    for m in _NEED.finditer(text or ""):
        for anchor in m.group(1).split(","):
            a = anchor.strip().lstrip("#")
            if re.fullmatch(r"A\d+", a) and a not in out:
                out.append(a)
    return out
