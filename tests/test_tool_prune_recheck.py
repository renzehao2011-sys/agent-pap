"""R2 tool-pruning recheck: preserve capability boundary, compare three conditions."""
from __future__ import annotations

import importlib
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "experiments"))
tool_prune = importlib.import_module("tool_prune")


def test_conditions_keep_core_and_drop_unrelated_tools():
    conditions = tool_prune.condition_tools(
        "修改 coupon 并给出完整新内容", tool_prune.TOOLS)
    assert conditions["full"] == sorted(tool_prune.TOOLS)
    assert conditions["core"] == ["observe", "act", "verify"]
    assert conditions["selected"] == ["observe", "act", "verify"]
    assert "deploy" not in conditions["selected"]


def test_selected_condition_adds_relevant_non_core_tool():
    conditions = tool_prune.condition_tools(
        "发布部署并测试", tool_prune.TOOLS)
    assert ["observe", "act", "verify"] == conditions["selected"][:3]
    assert "deploy" in conditions["selected"]
    assert "notify" not in conditions["selected"]


def test_condition_blocks_use_the_current_task_text():
    assert "deploy" in tool_prune.condition_block(
        "发布部署并测试", "selected")
    assert "deploy" not in tool_prune.condition_block(
        "修改 coupon 并给出完整新内容", "selected")


def test_main_runs_three_conditions_without_model(monkeypatch, tmp_path):
    calls = []

    def fake_run(cond_key, label):
        calls.append(label)
        return [{"cond": label, "task": "T1", "run": 1,
                 "out": 10, "pass": True, "n_tools": 3,
                 "block_bytes": 20, "elapsed_ms": 100}]

    (tmp_path / "results").mkdir()
    monkeypatch.setattr(tool_prune, "run", fake_run)
    monkeypatch.setattr(tool_prune, "ROOT", tmp_path)
    assert tool_prune.main() == 0
    assert calls == ["全量12", "核心3", "选中(含核心)"]
    assert (tmp_path / "results" / "tool_prune_recheck.json").is_file()
