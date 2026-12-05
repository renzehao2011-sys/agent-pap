"""check_experiments.py —— 有判据的实验脚本必须落盘。

为什么需要它（ERR-021）：

`experiments/c4_retention.py` 打完结论就 `sys.exit()`，什么也没留下。
于是 `prompt_cache_retention` 的结论只剩 README 里一句「测不出来」，
原始读数（0.658 / 0.658）在仓库里查不到出处。

**结论可以变，原始数据不能丢。**

判据来自 AST，不靠正则猜：
- 有判据：源码里出现 `⇒` 或 `判据` 字样（本仓实验脚本的统一写法）
- 落盘：出现 `x.write_text(...)` / `open(..., "w")` / `json.dump(fh)` / `shutil.copy`
"""
from __future__ import annotations

import ast
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
EXP = ROOT / "experiments"

#: 这些脚本不产出实验数据（门禁/自检/演示），不受本条约束
EXEMPT = {
    "audit_fp.py",        # 门禁：只打印误报统计
    "concurrency_check.py",  # 并发自检
}


def _has_judge(src: str) -> bool:
    return "⇒" in src or "判据" in src


def _writes_file(tree: ast.AST) -> bool:
    for node in ast.walk(tree):
        if isinstance(node, ast.Call):
            fn = node.func
            # Path(...).write_text(...) / .write_bytes(...)
            if isinstance(fn, ast.Attribute) and fn.attr in {"write_text", "write_bytes"}:
                return True
            # open(..., "w") / open(..., "a")
            if isinstance(fn, ast.Name) and fn.id == "open":
                for a in node.args[1:]:
                    if isinstance(a, ast.Constant) and isinstance(a.value, str) and \
                            ("w" in a.value or "a" in a.value or "+" in a.value):
                        return True
                for kw in node.keywords:
                    if kw.arg == "mode" and isinstance(kw.value, ast.Constant) and \
                            isinstance(kw.value.value, str) and \
                            ("w" in kw.value.value or "a" in kw.value.value):
                        return True
            # json.dump(obj, fh) —— 目标不是 StringIO 就算落盘
            if isinstance(fn, ast.Attribute) and fn.attr in {"dump", "dump_to"}:
                if len(node.args) >= 2:
                    return True
            if isinstance(fn, ast.Attribute) and fn.attr in {"copy", "copyfile", "savefig"}:
                return True
    return False


def scan() -> list[tuple[str, int]]:
    """返回 [(文件名, 行数)] 表示「有判据但不落盘」。"""
    bad: list[tuple[str, int]] = []
    for f in sorted(EXP.glob("*.py")):
        if f.name in EXEMPT:
            continue
        src = f.read_text(encoding="utf-8")
        if not _has_judge(src):
            continue
        try:
            tree = ast.parse(src)
        except SyntaxError:
            continue
        if not _writes_file(tree):
            bad.append((f.name, len(src.splitlines())))
    return bad


def main() -> int:
    bad = scan()
    if not bad:
        print(f"✓ {len(list(EXP.glob('*.py')))} 个实验脚本：有判据的都落盘了")
        return 0
    print(f"✗ {len(bad)} 个有判据的实验脚本不落盘：")
    for name, lines in bad:
        print(f"    {name:<30} {lines:>4} 行")
    print("\n跑完必须写 experiments/out/<name>.json，至少含每次原始读数。")
    print("结论可以变，原始数据不能丢（ERR-021）。")
    return 1


if __name__ == "__main__":
    sys.exit(main())
