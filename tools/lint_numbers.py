"""lint_numbers.py —— 数字必须交代口径。

为什么需要它：同一个错误（把一次观测当事实）在这个项目里犯了三次
（假信封 / 单次通过率 / 5 次采样分类）。人靠自觉挡不住，得让机器挡。

规则：README 里出现的**测量类数字**（百分数、小数值）同行必须带口径标记，
    形如 `n=5`、`5 次`、`单次采样`、`作废`、`区间`。
豁免：`<!-- lint:ignore-start -->` 与 `<!-- lint:ignore-end -->` 之间跳过。
"""
from __future__ import annotations

import pathlib
import re
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
TARGETS = ["README.md", "docs/PARAM_SENSITIVITY.md", "docs/TODO.md", "docs/FUTURE_PROJECTS.md"]
# 只查「结论性指标」——正是 e02/e03 犯的那类：通过率 / 命中率 / 成功率 / P 值。
# 成本数字（0.001885 元）、字节数不在此列：它们的口径是「一次计算的确定性结果」，不涉及采样。
KEYWORD = re.compile(r"通过率|命中率|成功率|PASS 率|p\s*=|稳定")
NUM = re.compile(r"(\d+\.\d+%|\d+%)")
# 口径标记：出现任意一个就算交代过了
MARK = re.compile(r"n=\d+|n\s*[≥>=]\s*\d+|\d+/\d+|\d+\s*次|单次|作废|区间|采样|样本|±")
# 第二类检查（ERR-020 / AI-PAT-002 预防）：
# 否定式结论比肯定式危险——「测不出来」看起来像谨慎，实际把「我没测出」
# 升级成了「它不重要」，而且没人会去验证一个「没测出来」的东西。
# 只查**加粗的**否定结论（那是结论的标记），同段落必须交代样本。
BOLD_NEG = re.compile(r"\*\*(测不出来|不敏感|无影响|不是瓶颈)\*\*")
NEG_MARK = re.compile(r"n=\d+|\d+\s*条|\d+\s*次|\d+\s*个文件|样本|采样|金标|作废")

IGNORE_START = "<!-- lint:ignore-start"
IGNORE_END = "<!-- lint:ignore-end"


def check_negation(path: pathlib.Path) -> list[tuple[int, str, str]]:
    """否定式结论必须交代样本边界。"""
    bad: list[tuple[int, str, str]] = []
    lines = path.read_text(encoding="utf-8").splitlines()
    skipping = False
    for i, line in enumerate(lines):
        if IGNORE_START in line:
            skipping = True
            continue
        if IGNORE_END in line:
            skipping = False
            continue
        if skipping:
            continue
        m = BOLD_NEG.search(line)
        if not m:
            continue
        if line.lstrip().startswith("#"):      # 标题行：样本在下面正文里
            continue
        # 同段落（到空行）内找标记
        para = [line]
        j = i + 1
        while j < len(lines) and lines[j].strip():
            para.append(lines[j])
            j += 1
        block = "\n".join(para)
        if "同上" in line and i > 0:           # 表格行引用上一行的口径
            block += "\n" + lines[i - 1]
        if not NEG_MARK.search(block):
            bad.append((i + 1, m.group(1), line.strip()[:70]))
    return bad


def check_gate_count() -> list[tuple[int, str, str]]:
    """README 说的门禁道数，必须等于 run.sh 里的命令条数（ERR-019 预防）。

    「十一项门禁」实际十道，两个文件都这么写、没人回头数过。
    """
    run = ROOT / "run.sh"
    readme = ROOT / "README.md"
    if not run.exists() or not readme.exists():
        return []
    cmds = sum(1 for ln in run.read_text(encoding="utf-8").splitlines()
               if ln.startswith("python3 "))
    m = re.search(r"^## (\d+)\s*道门禁", readme.read_text(encoding="utf-8"), re.M)
    if not m:
        return []
    claimed = int(m.group(1))
    if claimed != cmds:
        return [(0, str(claimed), f"README 写 {claimed} 道门禁，run.sh 实际 {cmds} 条命令")]
    return []


def check(path: pathlib.Path) -> list[tuple[int, str, str]]:
    bad = []
    skipping = False
    for i, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        if IGNORE_START in line:
            skipping = True
            continue
        if IGNORE_END in line:
            skipping = False
            continue
        if skipping:
            continue
        if not KEYWORD.search(line):
            continue
        for m in NUM.finditer(line):
            if not MARK.search(line):
                bad.append((i, m.group(0), line.strip()[:70]))
    return bad


def main() -> int:
    total = 0
    for name in TARGETS:
        p = ROOT / name
        if not p.exists():
            continue
        bad = check(p)
        neg = check_negation(p)
        total += len(bad) + len(neg)
        for line_no, num, ctx in bad:
            print(f"{name}:{line_no}  {num:>8s}  {ctx}")
        for line_no, word, ctx in neg:
            print(f"{name}:{line_no}  {word:>8s}  {ctx}  ← 否定结论没交代样本")
    gate = check_gate_count()
    for line_no, num, ctx in gate:
        print(f"README.md:{line_no}  {num:>8s}  {ctx}  ← 门禁道数与 run.sh 不符")
    total += len(gate)

    if total:
        print(f"\n{total} 处没交代口径。数字加 `n=5` / `5 次` / `单次采样`；"
              f"否定结论（**测不出来** / **不敏感**）要写「在几条 / 几个样本上」。\n"
              f"或把整段包进 lint:ignore 并说明为什么豁免。")
        return 1
    print("数字口径检查通过")
    return 0


if __name__ == "__main__":
    sys.exit(main())
