"""MVP 入口（`pap.run_task`）的纯函数测试。

不调模型 —— 只测「探测输入」这部分，因为它是 MVP 最容易出错的地方：
探测错了会让模型改错文件，而结果仍然是 PASS，属于静默错误。
"""
from __future__ import annotations

import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from pap import compiler  # noqa: E402
from pap.run_task import HINT, find_sources, find_test, resolve_paths  # noqa: E402


def _mk(tmp: pathlib.Path, files: dict[str, str]) -> pathlib.Path:
    for rel, body in files.items():
        p = tmp / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(body, encoding="utf-8")
    return tmp


def test_find_sources_prefers_src(tmp_path):
    _mk(tmp_path, {"src/a.py": "x=1", "src/b.py": "y=2", "top.py": "z=3"})
    assert find_sources(tmp_path) == ["src/a.py", "src/b.py"]


def test_find_sources_falls_back_to_root(tmp_path):
    """没有 src/ 时退到根目录 —— 小而平的项目也能用。"""
    _mk(tmp_path, {"a.py": "x=1", "b.py": "y=2"})
    assert find_sources(tmp_path) == ["a.py", "b.py"]


def test_find_test_single(tmp_path):
    _mk(tmp_path, {"tests/test_only.py": ""})
    assert find_test(tmp_path) == "tests/test_only.py"


def test_find_test_ambiguous_is_explicit(tmp_path):
    """多个测试文件时必须报歧义，不能随便挑一个 —— 挑错等于验错东西。"""
    _mk(tmp_path, {"tests/test_a.py": "", "tests/test_b.py": ""})
    got = find_test(tmp_path)
    assert got.startswith("AMBIGUOUS:")
    assert "tests/test_a.py" in got and "tests/test_b.py" in got


def test_find_test_none(tmp_path):
    _mk(tmp_path, {"src/a.py": "x=1"})
    assert find_test(tmp_path) is None


def test_compiler_extracts_path_from_task():
    """任务里点名文件时，compiler 要能提出来 —— MVP 靠它收窄 allowlist。"""
    ir = compiler.compile_intent("改 src/text.py 的 truncate，中文算两个宽度")
    assert ir["scope"]["paths"] == ["src/text.py"]


def test_compiler_returns_empty_when_no_path():
    """任务没点名文件时返回空，MVP 才会退到「全部源码」。"""
    ir = compiler.compile_intent("把所有函数都加类型注解")
    assert ir["scope"]["paths"] == []


def test_task_path_wins_over_all_sources(tmp_path):
    """有任务路径时，allowlist 只含那个文件 —— 防止模型改错文件后仍 PASS。

    **必须调 resolve_paths 真实现**。第一版在测试里把优先级逻辑复刻了一遍，
    改坏真实代码它照样绿（反向验证发现的假测试）。
    """
    _mk(tmp_path, {"src/a.py": "x=1", "src/b.py": "y=2"})
    assert resolve_paths(tmp_path, "改 src/a.py 的 x") == ["src/a.py"]


def test_cli_paths_beat_task_path(tmp_path):
    """命令行 --paths 优先级最高。"""
    _mk(tmp_path, {"src/a.py": "x=1", "src/b.py": "y=2"})
    assert resolve_paths(tmp_path, "改 src/a.py", ["src/b.py"]) == ["src/b.py"]


def test_no_task_path_falls_back_to_all(tmp_path):
    """任务没点名文件时用全部源码。"""
    _mk(tmp_path, {"src/a.py": "x=1", "src/b.py": "y=2"})
    assert resolve_paths(tmp_path, "把所有函数加类型注解") == ["src/a.py", "src/b.py"]


def test_hint_carries_literal_meta_fields():
    """v_lean 的 system 不含 ENVELOPE；HINT 必须自己给出七行字段模板。

    否则模型会拿 user 里的 mandate 字段当 META，parse 或许能过但 E.check 必炸。
    """
    for field in ("s:", "conf:", "next:", "intent:", "tokens_used:",
                  "verify:", "artifacts:"):
        assert field in HINT, field
    assert "=== META ===" in HINT and "=== DELTA ===" in HINT and "=== NOTE ===" in HINT
    assert "NOTE 不超过 120 字" in HINT
