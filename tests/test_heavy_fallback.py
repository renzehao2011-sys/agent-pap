"""`light_fallback` 降级契约的检查（§11）。

规则：`heavy/` 下每个模块必须声明它在 Light 线怎么退化。

为什么：Light 用户没装 Heavy 时，仍要能改参数、能跑。
如果 Heavy 模块没有降级实现，Light 就只能在「手改 JSON」和「不能用」之间选。
降级契约强制每个 Heavy 能力都有一个「语义等价或明确近似」的简化版。

当前 `heavy/` 还没有 Python 模块，所以这些测试检查的是**骨架是否就绪**。
第一个 Heavy 模块落地时，它们会自动开始生效。
"""
from __future__ import annotations

import ast
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

HEAVY = ROOT / "heavy"

# 合法的降级语义。none 只允许训练类模块——训练出的模型在 Light 下确实不存在。
VALID_SEMANTICS = {"equivalent", "approximate", "none"}


def _heavy_modules() -> list[pathlib.Path]:
    """heavy/ 下的 Python 模块（排除 __init__.py 和私有文件）。"""
    if not HEAVY.is_dir():
        return []
    return [p for p in HEAVY.rglob("*.py")
            if p.name != "__init__.py" and not p.name.startswith("_")]


def _fallback_of(path: pathlib.Path) -> dict | None:
    """从模块源码里取出 LIGHT_FALLBACK 字面量，不执行代码。"""
    try:
        tree = ast.parse(path.read_text(encoding="utf-8"))
    except SyntaxError:
        return None
    for node in tree.body:
        if isinstance(node, ast.Assign):
            for t in node.targets:
                if isinstance(t, ast.Name) and t.id == "LIGHT_FALLBACK":
                    try:
                        val = ast.literal_eval(node.value)
                    except ValueError:
                        return None
                    return val if isinstance(val, dict) else None
    return None


def test_heavy_skeleton_exists():
    """heavy/ 目录与说明存在 —— 删掉它 Light 也能跑，但契约就没地方记了。"""
    assert HEAVY.is_dir(), "heavy/ 目录不存在"
    assert (HEAVY / "README.md").is_file(), "heavy/README.md 缺失：契约写在里面"


def test_every_heavy_module_declares_fallback():
    """每个 heavy 模块都要有 LIGHT_FALLBACK。"""
    bad = []
    for p in _heavy_modules():
        fb = _fallback_of(p)
        if fb is None:
            bad.append(f"{p.relative_to(ROOT)}: 缺 LIGHT_FALLBACK")
    assert not bad, (
        "Heavy 模块必须声明降级实现（见 docs/TWO_LINES.md §11）：\n" + "\n".join(bad))


def test_fallback_has_valid_semantics():
    """LIGHT_FALLBACK 必须带合法的 semantics 字段。"""
    bad = []
    for p in _heavy_modules():
        fb = _fallback_of(p)
        if fb is None:
            continue          # 上面那条测试负责报
        sem = fb.get("semantics")
        if sem not in VALID_SEMANTICS:
            bad.append(f"{p.relative_to(ROOT)}: semantics={sem!r} 不在 {VALID_SEMANTICS}")
        if not fb.get("impl"):
            bad.append(f"{p.relative_to(ROOT)}: 缺 impl 字段")
    assert not bad, "降级声明不完整：\n" + "\n".join(bad)


def test_fallback_checker_detects_missing(tmp_path, monkeypatch):
    """反向验证：造一个没降级声明的模块，检查器必须报出来。

    这条测试守的是**检查器本身**。如果它不红，
    上面两条测试就只是「现在 heavy/ 是空的所以永远绿」的装饰。
    """
    fake = ROOT / "heavy" / "_probe_no_fallback.py"
    fake.write_text("VALUE = 1\n", encoding="utf-8")
    try:
        mods = _heavy_modules()
        # _probe_no_fallback.py 以下划线开头，会被过滤掉，所以换个名字验证
        fake2 = ROOT / "heavy" / "probe_no_fallback.py"
        fake2.write_text("VALUE = 1\n", encoding="utf-8")
        try:
            assert _fallback_of(fake2) is None, "没有 LIGHT_FALLBACK 的模块应返回 None"
            bad = [p for p in _heavy_modules() if _fallback_of(p) is None]
            assert bad, "检查器没发现缺降级的模块 —— 它失效了"
        finally:
            fake2.unlink()
    finally:
        fake.unlink()


def test_fallback_extracted_correctly(tmp_path):
    """合法声明能被 ast 取出来（不执行模块代码）。"""
    p = ROOT / "heavy" / "probe_with_fallback.py"
    p.write_text(
        'LIGHT_FALLBACK = {"impl": "config.params:load", '
        '"semantics": "equivalent", "note": "读固定参数表"}\n', encoding="utf-8")
    try:
        fb = _fallback_of(p)
        assert fb is not None
        assert fb["impl"] == "config.params:load"
        assert fb["semantics"] == "equivalent"
    finally:
        p.unlink()
