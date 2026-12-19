#!/usr/bin/env python3
"""从 TODO 里的 handoff 注释生成会话迁移摘要。

注释格式（HTML 注释，每个字段一行，可重复 decision/why/pitfall/constraint）：

    <!-- handoff
    step: T7-v1.7.0
    progress: ...
    decision: ...
    why: ...
    pitfall: ...
    constraint: ...
    -->

这是 T22 的生成器：把 agent 写在 TODO 大步骤边界的交接信息，收敛成一份
新会话可以直接读的摘要。不调用模型、不读取原始工具输出。
"""
from __future__ import annotations

import argparse
import datetime as _dt
import pathlib
import re
from dataclasses import dataclass

# 只认行首的注释块；文档行内用反引号举例时不会被当成真正的 handoff。
MARKER_RE = re.compile(r"^[ \t]*<!--\s*handoff\b(.*?)-->", re.S | re.M)
LIST_FIELDS = ("progress", "decision", "why", "pitfall", "constraint")
REQUIRED_LIST_FIELDS = ("progress", "decision", "why", "pitfall", "constraint")


class HandoffFormatError(ValueError):
    """TODO 中的 handoff 注释不合规。"""


@dataclass(frozen=True)
class HandoffNote:
    step: str
    progress: tuple[str, ...]
    decisions: tuple[str, ...]
    whys: tuple[str, ...]
    pitfalls: tuple[str, ...]
    constraints: tuple[str, ...]
    line: int = 0


def _parse_block(body: str, line: int) -> HandoffNote:
    fields: dict[str, list[str]] = {
        "step": [], **{name: [] for name in LIST_FIELDS},
    }
    for raw in body.splitlines():
        text = raw.strip()
        if not text:
            continue
        if ":" not in text:
            raise HandoffFormatError(
                f"{line} 行附近的 handoff 注释里有无法解析的行：{text!r}")
        key, value = text.split(":", 1)
        key, value = key.strip(), value.strip()
        if key not in fields:
            raise HandoffFormatError(
                f"{line} 行附近的 handoff 注释里有未知字段 {key!r}")
        if not value:
            raise HandoffFormatError(
                f"{line} 行附近的 handoff 注释里 {key} 为空")
        fields[key].append(value)

    if len(fields["step"]) != 1:
        raise HandoffFormatError(
            f"{line} 行附近的 handoff 注释必须有且只有一个 step")
    for name in REQUIRED_LIST_FIELDS:
        if not fields[name]:
            raise HandoffFormatError(
                f"{line} 行附近的 handoff 注释缺少字段 {name}")
    return HandoffNote(
        step=fields["step"][0],
        progress=tuple(fields["progress"]),
        decisions=tuple(fields["decision"]),
        whys=tuple(fields["why"]),
        pitfalls=tuple(fields["pitfall"]),
        constraints=tuple(fields["constraint"]),
        line=line,
    )


def parse_notes(text: str) -> list[HandoffNote]:
    """解析所有 ``<!-- handoff ... -->`` 块；空文本返回空列表。"""
    notes: list[HandoffNote] = []
    for match in MARKER_RE.finditer(text):
        line = text.count("\n", 0, match.start()) + 1
        notes.append(_parse_block(match.group(1), line))
    seen: set[str] = set()
    for note in notes:
        if note.step in seen:
            raise HandoffFormatError(f"handoff step 重复：{note.step}")
        seen.add(note.step)
    return notes


def select(notes: list[HandoffNote], step: str | None) -> list[HandoffNote]:
    if not step:
        return list(notes)
    picked = [n for n in notes if n.step == step]
    if not picked:
        raise HandoffFormatError(f"没有 step={step!r} 的 handoff 注释")
    return picked


def _bullets(values: tuple[str, ...]) -> list[str]:
    return [f"- {value}" for value in values]


def _render_one(note: HandoffNote, level: str) -> list[str]:
    lines: list[str] = []
    sections = [
        ("当前进度到哪了", note.progress),
        ("关键设计决策和原因", note.decisions),
        ("为什么这么解", note.whys),
        ("踩坑记录", note.pitfalls),
        ("下一步的隐含约束", note.constraints),
    ]
    for title, values in sections:
        lines.append(f"{level} {title}")
        lines.extend(_bullets(values))
        lines.append("")
    return lines


def render_summary(notes: list[HandoffNote], *, source: str = "",
                   generated_at: str = "", topic: str = "") -> str:
    if not notes:
        raise HandoffFormatError("没有可渲染的 handoff 注释")
    title = topic or (notes[0].step if len(notes) == 1 else "会话交接")
    lines = [f"# 迁移摘要：{title}", ""]
    if generated_at:
        lines.append(f"> 生成时间：{generated_at}")
    if source:
        lines.append(f"> 来源：{source} 的 handoff 注释")
    if generated_at or source:
        lines.append("")
    if len(notes) == 1:
        lines.extend(_render_one(notes[0], "##"))
    else:
        for note in notes:
            lines.append(f"## {note.step}")
            lines.append("")
            lines.extend(_render_one(note, "###"))
    return "\n".join(lines).rstrip() + "\n"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="TODO handoff 注释 -> 迁移摘要")
    parser.add_argument("--file", default="docs/TODO.md", help="TODO / 计划文件")
    parser.add_argument("--step", help="只生成指定 step 的摘要")
    parser.add_argument("--topic", help="迁移摘要标题")
    parser.add_argument("--out", help="写到文件；省略则打印到 stdout")
    parser.add_argument("--date", default=_dt.date.today().isoformat(),
                        help="生成时间（默认今天）")
    args = parser.parse_args(argv)

    text = pathlib.Path(args.file).read_text(encoding="utf-8")
    notes = select(parse_notes(text), args.step)
    if not notes:
        raise SystemExit(f"{args.file} 里没有 handoff 注释")
    rendered = render_summary(notes, source=args.file,
                              generated_at=args.date, topic=args.topic or "")
    if args.out:
        out = pathlib.Path(args.out)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(rendered, encoding="utf-8")
    else:
        print(rendered, end="")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
