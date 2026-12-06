"""T17：扫错误集的「预防」清单 —— 防止错误只记不改。

## 为什么需要它

错误集的「预防」段落写着 `- [ ]` 的条目，是**承诺要做的动作**。
但错误归档之后，没人回头勾——写了 80 个未完成项，等于什么都没承诺。

这个脚本扫出所有未勾选项，按文件分组，并给出每条的一行摘要。

## 用法

    python3 tools/scan_error_prevention.py            # 全部未完成项
    python3 tools/scan_error_prevention.py --file ERR-027   # 只看某个
    python3 tools/scan_error_prevention.py --count    # 只报数

## 它不是门禁

不阻断 run.sh —— 未完成项是**待办**，不是回归。
它的价值在于让「80 个未勾」这件事变得可见，而不是藏在一堆 markdown 里。
"""
from __future__ import annotations

import pathlib
import re
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent.parent / "error-dataset"
if not ROOT.exists():
    ROOT = pathlib.Path("/root/workspace/error-dataset")

DIRS = ("errors", "ai-patterns", "decisions")
PAT = re.compile(r"^\s*-\s*\[ \]\s*(.+)$")


def scan(only: str | None = None) -> list[dict]:
    out = []
    for d in DIRS:
        base = ROOT / d
        if not base.exists():
            continue
        for f in sorted(base.glob("*.md")):
            if only and only not in f.name:
                continue
            for line in f.read_text(encoding="utf-8").splitlines():
                m = PAT.match(line)
                if m:
                    out.append({"file": f"{d}/{f.name}", "text": m.group(1).strip()})
    return out


def main() -> int:
    args = sys.argv[1:]
    only = None
    if "--file" in args:
        i = args.index("--file")
        only = args[i + 1] if i + 1 < len(args) else None

    items = scan(only)
    if "--count" in args:
        print(f"未完成预防项：{len(items)} 条")
        return 0

    by_file: dict[str, list[str]] = {}
    for it in items:
        by_file.setdefault(it["file"], []).append(it["text"])

    for f, texts in by_file.items():
        print(f"\n{f}")
        for t in texts:
            print(f"  [ ] {t[:100]}")
    print(f"\n合计 {len(items)} 条未完成，涉及 {len(by_file)} 个文件")
    return 0


if __name__ == "__main__":
    sys.exit(main())
