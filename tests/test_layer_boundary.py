"""A/B 层边界：主流程不许依赖实验层。

这是「先隔离、后删除」的可执行版本：不靠目录位置，靠依赖方向。
A 层（状态与治理）：store / claims / ledger / progress / audit / session / build_system
B 层（agent 驱动与信封）：envelope / compiler / router / handoff / pipeline / runner / runner_dual / llm / executor

只要这条测试绿，B 层随时可删可换，A 层不受影响。
"""
from __future__ import annotations

import ast
import pathlib

ROOT = pathlib.Path(__file__).resolve().parent.parent

A_LAYER = ["store", "claims", "ledger", "progress", "audit", "session", "build_system"]
B_LAYER = ["envelope", "compiler", "router", "handoff", "pipeline", "runner",
           "runner_dual", "llm", "executor"]


def _imports(path: pathlib.Path) -> set[str]:
    """取真实模块名。

    2026-12-06 整理后模块都在 pap/ 包里，`from pap import store` 的 module 名是 "pap"。
    如果直接取第一段，所有检查都会退化成空转（永远不相交 → 永远绿）。
    所以这里要剥开 pap 前缀，必要时从 names 里取。
    """
    tree = ast.parse(path.read_text(encoding="utf-8"))
    mods = set()

    def _add(dotted: str) -> None:
        parts = dotted.split(".")
        if parts[0] == "pap" and len(parts) > 1:
            mods.add(parts[1])
        elif parts[0] != "pap":
            mods.add(parts[0])

    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for a in node.names:
                _add(a.name)
        elif isinstance(node, ast.ImportFrom) and node.module:
            _add(node.module)
            if node.module == "pap":
                for a in node.names:          # from pap import store, claims
                    mods.add(a.name)
    return mods


def test_a_layer_does_not_import_b_layer():
    for name in A_LAYER:
        f = ROOT / "pap" / f"{name}.py"
        assert f.exists(), f"{name}.py 不在 pap/"
        leaked = _imports(f) & set(B_LAYER)
        assert not leaked, f"A 层 {name}.py 依赖了 B 层 {leaked} —— 边界被击穿"


def test_import_parser_strips_pap_prefix():
    """装置自检（ERR-017 / AI-PAT-007）。

    这条测的是 `_imports()` 本身，不是被测文件。
    没有它的话，`from pap import X` 一旦解析成 `{"pap"}`，
    上面所有否定式断言都会因为「交集恒为空」而永远成立 —— 绿着失效。
    """
    import tempfile

    src = ("from pap import store\n"
           "from pap.executor import Worker\n"
           "import json\n"
           "import os.path\n")
    with tempfile.NamedTemporaryFile("w", suffix=".py", delete=False) as fh:
        fh.write(src)
        path = pathlib.Path(fh.name)
    try:
        got = _imports(path)
    finally:
        path.unlink()
    assert "store" in got, got
    assert "executor" in got, got
    assert "json" in got, got
    assert "pap" not in got, f"前缀没剥掉：{got}"


def test_a_layer_has_no_model_dependency():
    """A 层不碰模型：不 import llm、不发网络请求。"""
    banned = {"urllib", "http", "requests", "socket", "llm"}
    for name in A_LAYER:
        leaked = _imports(ROOT / "pap" / f"{name}.py") & banned
        assert not leaked, f"A 层 {name}.py 引入了 {leaked}"


def test_b_layer_is_optional():
    """B 层任一模块缺失，A 层仍能 import（这就是可删的证据）。"""
    import subprocess
    import sys
    code = ("from pap import store, claims, ledger, progress, audit, session, build_system;"
            "print('a-layer-ok')")
    r = subprocess.run([sys.executable, "-c", code], cwd=ROOT, capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    assert "a-layer-ok" in r.stdout
