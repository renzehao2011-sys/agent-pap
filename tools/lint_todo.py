"""TODO.md 的自身一致性检查：同一编号在两处视图里的状态必须一致。

## 为什么需要它

`docs/TODO.md` 有两种视图：

- 按分类（L 类现在做 / X 类要大量评估 / H 类要大改算力）
- 按来源（欠账 A–H，逐条记「这账是怎么欠下的」）

同一个编号（如 `D19`）会在两处出现。这不是冗余 —— 两种视图回答不同问题：
「现在我该做什么」和「这账是怎么欠下的」。

**但它有代价**：一处标了 ✅、另一处没标，就没人知道到底做没做。
2026-12-07 实测：43 个「未完成」里有 9 个是假未完成（另一处其实标了 ✅）。

## 判据

同一编号的所有出现，`✅` 状态必须一致。

    python3 tools/lint_todo.py
"""
from __future__ import annotations

import pathlib
import re
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
TODO = ROOT / "docs" / "TODO.md"

#: `| **D19** ... |` 或 `| **D19 ✅** ... |`（E-R 这种带连字符的编号也要认）
ROW = re.compile(r"^\|\s*\*\*([DTS]\d+[a-z]?|H\d+|E-R)\*?\*?\s*([^|]*)\|")


def collect(text: str) -> dict[str, list[bool]]:
    """编号 → 每次出现是否带 ✅。

    **只看表格的第一格**（编号+状态列）。
    第一版查整行有没有 ✅ —— 于是 `**D16** ◐` 那一行因为描述里写着
    「2026-12-06 撤回 ✅」被当成已完成，假的一致就这么混过去了。
    状态是「那一格里的记号」，不是「这一行出现过 ✅」。
    """
    out: dict[str, list[bool]] = {}
    for ln in text.splitlines():
        m = ROW.match(ln)
        if not m:
            continue
        # ROW 的 group(2) 是第一格中编号之后到 | 之前的剩余文本
        status_cell = m.group(2) or ""
        out.setdefault(m.group(1), []).append("✅" in status_cell)
    return out


def check(text: str | None = None) -> list[str]:
    text = text if text is not None else TODO.read_text(encoding="utf-8")
    state = collect(text)
    bad = []
    for num, flags in sorted(state.items()):
        if len(set(flags)) > 1:
            where = "、".join("✅" if f else "未标" for f in flags)
            bad.append(f"{num}：{len(flags)} 处出现，状态 {where} —— 两处视图必须一致")
    return bad


def todo_items(text: str | None = None) -> list[str]:
    """真正未完成的编号（所有出现都没 ✅）。"""
    text = text if text is not None else TODO.read_text(encoding="utf-8")
    state = collect(text)
    return sorted(n for n, f in state.items() if not any(f))


def main() -> int:
    bad = check()
    if bad:
        for b in bad:
            print(f"  ✗ {b}")
        return 1
    items = todo_items()
    print(f"TODO 状态一致；真正未完成 {len(items)} 项")
    if "--list" in sys.argv:
        for i in items:
            print(f"  {i}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
