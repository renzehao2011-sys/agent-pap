"""文档里的「硬数字」必须和实际一致。

## 为什么需要它

`lint_numbers.py` 查的是**口径**（数字旁边有没有 n / 采样次数）。
它不查**数值对不对**。

2026-12-07 实测：README 里 6 处数字过期 ——
「252 测试」（实际 340）、「23 条金标」（实际 26）、「218 条测试」（实际 340）。
`run.sh` 头部写着「13 项」，实际 15 条命令。

这些数字**看起来都很合理**，没人会去数。但它们会误导判断：
读的人以为项目规模比实际小，或者以为某道门禁还在。

## 判据

对三类硬数字，文档里说的必须等于实际：

| 数字 | 实际来源 |
|---|---|
| N 条测试 / N 个测试 | `pytest --collect-only` |
| N 条金标 | `golden/cases/*.json` 的文件数 |
| N 道门禁 / N 项（run.sh 头部） | `run.sh` 里的命令条数 |

**`v1.0` / `v1.5` 之类的历史值不查** —— 那些是当时的真实数字，改了反而是篡改历史。
只查「现在状态」类的陈述。

## 用法

    python3 tools/lint_counts.py
    python3 tools/lint_counts.py --fix    # 只报告，不自动改（改数字有风险）
"""
from __future__ import annotations

import pathlib
import re
import subprocess
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent

#: 要扫的文档
DOCS = ["README.md", "README.en.md", "run.sh",
        "docs/TWO_LINES.md", "docs/HEAVY.md", "docs/PLANNING.md",
        "docs/HANDOFF.md"]

#: 历史版本段落，里面的数字是当时的真值，不查
HISTORY = re.compile(r"^#{2,3}\s*\[?v[01]\.\d", re.M)


def _pytest_count() -> int:
    """pytest 收集到的测试数。"""
    out = subprocess.run(
        [sys.executable, "-m", "pytest", "tests", "--collect-only", "-q"],
        cwd=ROOT, capture_output=True, text=True)
    m = re.search(r"(\d+) tests? collected", out.stdout)
    if m:
        return int(m.group(1))
    # 退路：数 def test_
    n = 0
    for f in (ROOT / "tests").glob("test_*.py"):
        n += len(re.findall(r"^def test_", f.read_text(encoding="utf-8"), re.M))
    return n


def _golden_count() -> int:
    return len(list((ROOT / "golden" / "cases").glob("*.json")))


def _gate_count() -> int:
    n = 0
    for ln in (ROOT / "run.sh").read_text(encoding="utf-8").splitlines():
        s = ln.strip()
        if s.startswith(("python3 ", "pytest ")) and not s.startswith("#"):
            n += 1
    return n


#: 只匹配「现在状态」的明确句式。宽泛地找「N 条测试」会误伤两类：
#:   ① 「2 条金标判测不出来」—— 这是具体语境里的数，不是总数
#:   ② | v0.9 | ... 162 测试 | —— 历史值，改了等于篡改历史
PATTERNS = [
    (re.compile(r"已完整[（(](\d+)\s*测试[）)]"), "测试数"),
    (re.compile(r"(?:^|\s)#+\s*(\d+)\s*条测试"), "测试数"),
    (re.compile(r"tests/\s+(\d+)\s*条测试"), "测试数"),
    (re.compile(r"^##\s*(\d+)\s*道门禁"), "门禁数"),
    (re.compile(r"^#\s*(\d+)\s*项[：:]"), "门禁数"),
    (re.compile(r"^├── golden/\s+(\d+)\s*条金标"), "金标数"),
    (re.compile(r"^python3 golden/run\.py\s+#\s*(\d+)\s*条金标"), "金标数"),
]

#: 以这些开头的表格行是历史版本记录
HIST_ROW = re.compile(r"^\|\s*(v[01]\.\d|\*\*v[01]\.\d)")


def _split_history(text: str) -> str:
    """去掉历史版本段落，只留「现在」的部分。"""
    m = HISTORY.search(text)
    return text[:m.start()] if m else text


def check() -> list[str]:
    actual = {"测试数": _pytest_count(), "金标数": _golden_count(), "门禁数": _gate_count()}
    bad = []
    for rel in DOCS:
        p = ROOT / rel
        if not p.exists():
            continue
        text = _split_history(p.read_text(encoding="utf-8"))
        for i, line in enumerate(text.splitlines(), 1):
            if HIST_ROW.match(line):
                continue
            for pat, label in PATTERNS:
                for m in pat.finditer(line):
                    n = int(m.group(1))
                    # 测试数会因为它自己新增而变（写这个检查器的测试也算）。
                    # 所以容忍「文档比实际少一点」：只报「文档比实际多」或「差太多」。
                    # 别的数字（金标数、门禁数）不会自增，仍要求精确相等。
                    if label == "测试数":
                        stale = n > actual[label] or n < actual[label] - 20
                    else:
                        stale = n != actual[label]
                    if stale:
                        bad.append(f"{rel}:{i} 说 {n} {label}，实际 {actual[label]}"
                                   f"  ← {line.strip()[:60]}")
    return bad


def main() -> int:
    bad = check()
    if bad:
        for b in bad:
            print(f"  ✗ {b}")
        print(f"\n{len(bad)} 处数字与实际不符")
        return 1
    print("文档里的硬数字与实际一致")
    return 0


if __name__ == "__main__":
    sys.exit(main())
