"""档位自检：当前配置有没有越档。

扫三件事：
1. 代码里有没有直接做危险动作而没先问 profile.allow()
2. 三条红线有没有被绕过
3. 当前档位下，哪些已实现的优化属于越档

用法：
    python3 tools/profile_check.py
    PAP_PROFILE=standard python3 tools/profile_check.py

退出码 1 = 发现越档。
"""
from __future__ import annotations

import pathlib
import re
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from pap import profile  # noqa: E402

# 危险动作名 → 在代码里长什么样（用于反查有没有绕过 allow）
CALL_SITES = {
    "auto_trim_context": re.compile(r"auto_trim|trim_context\(|_trim_history\("),
    "auto_drop_original": re.compile(r"drop_original|del\s+\w*original"),
    "auto_remove_tools": re.compile(r"remove_tools?\(|TOOLS\s*=\s*\[", ),
    "auto_disable_tools": re.compile(r"disable_tools?\(|unregister\("),
    "self_grade_pass": re.compile(r"self_grade|same_context_pass"),
    "score_threshold_pass": re.compile(r"score\s*>=\s*\d+\s*(?:and|:)\s*pass"),
    "skip_bidirectional_verify": re.compile(r"skip_(?:mutation|bidirectional)"),
}

SKIP_DIRS = {"__pycache__", ".git", "snapshots"}
SKIP_FILES = {"profile.py", "profile_check.py", "test_profile.py"}


def _py_files() -> list[pathlib.Path]:
    return [p for p in ROOT.rglob("*.py")
            if not (set(p.parts) & SKIP_DIRS) and p.name not in SKIP_FILES]


def scan_bypass() -> list[dict]:
    """找「直接做了危险动作、没走 allow()」的调用点。"""
    hits = []
    for p in _py_files():
        try:
            lines = p.read_text(encoding="utf-8").splitlines()
        except (UnicodeDecodeError, OSError):
            continue
        for i, line in enumerate(lines, 1):
            s = line.strip()
            if s.startswith("#") or s.startswith('"'):
                continue
            for action, pat in CALL_SITES.items():
                if not pat.search(line):
                    continue
                # 同一行或上一行出现 profile.allow / profile.require 就算合规
                ctx = "\n".join(lines[max(0, i - 3):i + 1])
                if "profile.allow" in ctx or "profile.require" in ctx:
                    continue
                hits.append({"file": p.relative_to(ROOT), "line": i,
                             "action": action, "text": s[:90]})
    return hits


def report_current() -> int:
    print(f"当前档位：{profile.describe()}\n")

    if profile.is_conservative():
        blocked = sorted(profile.RISKY_ACTIONS)
        print(f"保守档：{len(blocked)} 个危险动作全部禁止")
        for a in blocked:
            tag = "红线" if a in profile.RED_LINES else "可升档"
            print(f"  [{tag}] {a}")
    else:
        print("标准档：危险动作已解禁（红线仍然禁止）")
        for a in sorted(profile.RED_LINES):
            print(f"  [红线] {a} — 仍然禁止")
    print()
    return 0


def main() -> int:
    rc = report_current()

    hits = scan_bypass()
    if hits:
        print(f"⚠ 发现 {len(hits)} 处绕过档位检查的调用：")
        for h in hits:
            print(f"  {h['file']}:{h['line']}  [{h['action']}]  {h['text']}")
        print("\n处理：调用前加 profile.require(action)，或在注释里说明为什么安全。")
        rc = 1
    else:
        print("✓ 未发现绕过档位检查的危险调用")

    # 红线：无论什么档位，这几条必须能验证。**缺一条就算红线破了**，要红。
    print("\n红线自查（缺一即红）：")
    redline = [
        ("双向验证可用", (ROOT / "tools/mutation_check.py").exists()),
        ("恒真断言可扫", (ROOT / "tools/chain_audit.py").exists()),
    ]
    for name, ok in redline:
        print(f"  {'✓' if ok else '✗'} {name}")
        if not ok:
            rc = 1

    # 能力状态：还没实现的东西如实显示，**不影响退出码**。
    # 门禁管的是「有没有越档 / 有没有破红线」，不是「某个能力做完了没有」。
    #
    # ERR-022：这里原来检查 `pap/runner.py` 存在 —— 文件存在和「生成/审核隔离」
    # 毫无关系，是一条假检查，却一直显示 ✓。现在如实标未实现。
    print("\n能力状态（仅供参考，不影响退出码）：")
    capability = [
        ("生成/审核隔离（审查子 agent）", False, "T14 / ERR-022"),
        ("审查归档（reviews 落盘）", (ROOT / "pap/reviews.py").exists(), "T13 ✅"),
        ("场景化抽检（conf 三档）", False, "T14"),
    ]
    for name, ok, note in capability:
        print(f"  {'✓' if ok else '✗'} {name:<28} {note}")
    return rc


if __name__ == "__main__":
    sys.exit(main())
