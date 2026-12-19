"""金标设计规范检查（T21）。

规范见 docs/GOLDEN_NORM.md。本工具负责**静态**约束 + 新金标的参考解验证：

- 必需字段 / id 与文件名一致 / level 合法 / 来源非空
- base 路径安全、不含 tests/、Python 可解析
- test 有测试函数、每个测试有断言且调用被测代码
- 禁止 skip/xfail、恒真断言、时间/随机/网络/子进程依赖
- 新金标必须有 reference；旧 26 条在 legacy_no_reference.txt 豁免
- reference（overlay）在临时目录里必须让测试全过

起始必挂 → 由 tools/check_base_state.py + tests/test_golden_health.py 守；
变异敏感 → 由 tools/mutation_check.py 守。
"""
from __future__ import annotations

import ast
import json
import pathlib
import re
import shutil
import subprocess
import sys
import tempfile

ROOT = pathlib.Path(__file__).resolve().parent.parent
CASES = ROOT / "golden" / "cases"
LEGACY = ROOT / "golden" / "legacy_no_reference.txt"

REQUIRED = ("id", "level", "task", "base", "test", "source")
LEVELS = {"L1", "L2", "L3"}
ID_RE = re.compile(r"^g\d{2,}_[a-z0-9_]+$")
FORBIDDEN_IMPORTS = {
    "random", "time", "datetime", "socket", "requests",
    "urllib", "http", "subprocess",
}
TAUTOLOGY = re.compile(
    r"assert\s+.*\s+if\s+False\s+else\s+|assert\s+True\b|assert\s+.*\bor\s+True\b")
SKIP_RE = re.compile(
    r"\bpytest\.skip\b|\bpytest\.mark\.(?:skip|skipif|xfail)\b|\bpytest\.xfail\b")


def load_legacy(path: pathlib.Path = LEGACY) -> set[str]:
    if not path.exists():
        return set()
    out = set()
    for ln in path.read_text(encoding="utf-8").splitlines():
        ln = ln.strip()
        if ln and not ln.startswith("#"):
            out.add(ln)
    return out


def _safe_rel(rel) -> str | None:
    """返回错误描述；None 表示安全。"""
    if not isinstance(rel, str) or not rel.strip():
        return "路径为空"
    if "\\" in rel:
        return f"{rel!r} 含反斜杠"
    p = pathlib.PurePosixPath(rel)
    if p.is_absolute() or ".." in p.parts:
        return f"{rel!r} 不是仓库内相对路径"
    if p.parts and p.parts[0] == "tests":
        return f"{rel!r} 位于 tests/（验收测试不可由解改）"
    if p.name == "conftest.py":
        return f"{rel!r} 不能覆盖 conftest.py"
    if not p.parts:
        return f"{rel!r} 不是有效路径"
    return None


def _imported_tokens(tree: ast.AST) -> set[str]:
    toks: set[str] = set()
    for n in ast.walk(tree):
        if isinstance(n, ast.Import):
            for a in n.names:
                toks.add(a.name)
                toks.update(a.name.split("."))
        elif isinstance(n, ast.ImportFrom):
            if n.module:
                toks.add(n.module)
                toks.update(n.module.split("."))
            for a in n.names:
                toks.add(a.name)
    return toks


def _test_errors(test) -> list[str]:
    if not isinstance(test, str) or not test.strip():
        return ["test 不能为空"]
    try:
        tree = ast.parse(test)
    except SyntaxError as exc:
        return [f"test 不是合法 Python：{exc.msg}"]

    errors = []
    funcs = [n for n in tree.body
             if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))
             and n.name.startswith("test_")]
    if not funcs:
        errors.append("test 里没有 test_* 函数")
    for fn in funcs:
        if not any(isinstance(x, ast.Assert) for x in ast.walk(fn)):
            errors.append(f"{fn.name} 没有 assert")
        if not any(isinstance(x, ast.Call) for x in ast.walk(fn)):
            errors.append(f"{fn.name} 没有调用被测代码")
    for n in ast.walk(tree):
        if isinstance(n, ast.Assert) and isinstance(n.test, ast.Constant):
            errors.append("出现常量断言（assert 常量永远不会红）")
            break
    if TAUTOLOGY.search(test):
        errors.append("出现恒真/恒假断言写法（条件表达式短路 / 常量断言）")
    if SKIP_RE.search(test):
        errors.append("test 含 skip/xfail —— 金标不允许跳过")
    for tok in _imported_tokens(tree):
        if tok.split(".")[0] in FORBIDDEN_IMPORTS:
            errors.append(f"test 依赖非确定性模块：{tok}")
    return errors


def _overlay_errors(overlay, label: str) -> list[str]:
    errors = []
    if not isinstance(overlay, dict) or not overlay:
        return [f"{label} 必须是非空对象（相对路径 → 文件全文）"]
    for rel, body in overlay.items():
        bad = _safe_rel(rel)
        if bad:
            errors.append(f"{label}: {bad}")
            continue
        if not isinstance(body, str) or not body.strip():
            errors.append(f"{label} {rel}: 内容不能为空")
            continue
        if rel.endswith(".py"):
            try:
                ast.parse(body)
            except SyntaxError as exc:
                errors.append(f"{label} {rel}: 不是合法 Python：{exc.msg}")
    return errors


def case_errors(case: dict, *, legacy_ids: set[str] | frozenset = frozenset(),
                filename_stem: str | None = None) -> list[str]:
    errors: list[str] = []
    if not isinstance(case, dict):
        return ["金标必须是 JSON 对象"]
    for k in REQUIRED:
        if k not in case:
            errors.append(f"缺字段 {k}")
    cid = case.get("id")
    if not isinstance(cid, str) or not cid:
        errors.append("id 必须是非空字符串")
    else:
        if not ID_RE.match(cid):
            errors.append(f"id {cid!r} 不符合 gNN_xxx 格式")
        if filename_stem is not None and cid != filename_stem:
            errors.append(f"id {cid!r} 与文件名 {filename_stem!r} 不一致")
    if case.get("level") not in LEVELS:
        errors.append(f"level={case.get('level')!r} 不是 L1/L2/L3")
    if not isinstance(case.get("task"), str) or not case.get("task", "").strip():
        errors.append("task 不能为空")
    if not isinstance(case.get("source"), str) or not case.get("source", "").strip():
        errors.append("source 不能为空")

    base = case.get("base")
    if not isinstance(base, dict) or not base:
        errors.append("base 必须是非空对象")
        base = {}
    for rel, body in base.items():
        bad = _safe_rel(rel)
        if bad:
            errors.append(f"base: {bad}")
            continue
        if not isinstance(body, str) or not body.strip():
            errors.append(f"base {rel}: 内容不能为空")
            continue
        if rel.endswith(".py"):
            try:
                ast.parse(body)
            except SyntaxError as exc:
                errors.append(f"base {rel}: 不是合法 Python：{exc.msg}")

    test = case.get("test")
    errors.extend(_test_errors(test))
    if isinstance(test, str):
        try:
            tokens = _imported_tokens(ast.parse(test))
        except SyntaxError:
            tokens = set()
        stems = {pathlib.PurePosixPath(rel).stem for rel in base
                 if isinstance(rel, str) and rel.endswith(".py")}
        if stems and not (stems & tokens):
            errors.append(f"test 没有 import 任何 base 模块（{sorted(stems)}）")

    if "reference" in case:
        errors.extend(_overlay_errors(case["reference"], "reference"))
    elif cid not in legacy_ids:
        errors.append("新金标必须提供 reference（参考解 overlay）")

    return errors


def check_reference(case: dict) -> list[str]:
    """在临时目录里把 reference 叠到 base 上，测试必须全过。"""
    if "reference" not in case:
        return []
    cid = case.get("id", "?")
    ref = case.get("reference")
    if not isinstance(ref, dict):
        return [f"{cid}: reference 不是对象"]
    files = dict(case.get("base") or {})
    files.update(ref)
    d = pathlib.Path(tempfile.mkdtemp())
    try:
        for rel, body in files.items():
            p = d / rel
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(body, encoding="utf-8")
        (d / "tests").mkdir(exist_ok=True)
        (d / "tests/test_case.py").write_text(case["test"], encoding="utf-8")
        (d / "conftest.py").write_text(
            "import sys, pathlib\n"
            "sys.path.insert(0, str(pathlib.Path(__file__).parent / 'src'))\n"
            "sys.path.insert(0, str(pathlib.Path(__file__).parent))\n",
            encoding="utf-8")
        try:
            r = subprocess.run([sys.executable, "-m", "pytest", "tests/test_case.py", "-q"],
                               cwd=d, capture_output=True, text=True, timeout=60)
        except subprocess.TimeoutExpired:
            return [f"{cid}: reference 测试超时"]
        if r.returncode != 0:
            tail = (r.stdout + r.stderr).strip().splitlines()[-3:]
            return [f"{cid}: reference 后测试仍失败：" + " | ".join(tail)]
        return []
    finally:
        shutil.rmtree(d, ignore_errors=True)


def check(cases_dir: pathlib.Path = CASES, legacy_path: pathlib.Path = LEGACY,
          *, run_reference: bool = True) -> list[str]:
    errors: list[str] = []
    legacy = load_legacy(legacy_path)
    seen: set[str] = set()
    found: set[str] = set()
    for f in sorted(cases_dir.glob("*.json")):
        try:
            case = json.loads(f.read_text(encoding="utf-8"))
        except Exception as exc:                      # noqa: BLE001
            errors.append(f"{f.name}: JSON 解析失败：{exc}")
            continue
        if isinstance(case, dict) and isinstance(case.get("id"), str):
            if case["id"] in seen:
                errors.append(f"重复 id：{case['id']}")
            seen.add(case["id"])
            found.add(case["id"])
        for e in case_errors(case, legacy_ids=legacy, filename_stem=f.stem):
            errors.append(f"{f.name}: {e}")
        if run_reference:
            for e in check_reference(case if isinstance(case, dict) else {}):
                errors.append(f"{f.name}: {e}")
    for missing in sorted(legacy - found):
        errors.append(f"legacy 名单有过期条目：{missing} 没有对应金标")
    return errors


def main() -> int:
    errors = check()
    if errors:
        for e in errors:
            print(f"  ✗ {e}")
        return 1
    cases = sorted(CASES.glob("*.json"))
    legacy = load_legacy()
    no_ref = sum(1 for f in cases
                 if "reference" not in json.loads(f.read_text(encoding="utf-8")))
    print(f"金标规范检查通过：{len(cases)} 条（references 已验证；{no_ref} 条 legacy 无 reference）")
    return 0


if __name__ == "__main__":
    sys.exit(main())
