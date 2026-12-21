"""Compiler must not treat code identifiers or negated text as risky intent."""
from __future__ import annotations

from pap import compiler


def test_quoted_verify_does_not_make_intent_verify():
    task = ('在 pap/select_tools.py 新增 select_with_core('
            'task, tools, limit=None, core=("observe","act","verify"))')
    ir = compiler.compile_intent(task)
    assert ir["intent"] == "mutate"


def test_negated_delete_is_not_l2():
    task = "修改 pap/select_tools.py，核心工具永不删除；只增加新函数"
    ir = compiler.compile_intent(task)
    assert ir["mandate"]["risk"] == "L1"


def test_real_delete_still_l2():
    assert compiler.compile_intent("删除 src/legacy.py")["mandate"]["risk"] == "L2"
    assert compiler.compile_intent("不要删除 A，删除 src/b.py")["mandate"]["risk"] == "L2"


def test_negation_in_clause_is_not_l2():
    task = "修改实验脚本；旧 experiments/results/tool_prune.json 未被修改或删除"
    assert compiler.compile_intent(task)["mandate"]["risk"] == "L1"


def test_second_clause_delete_still_l2():
    assert compiler.compile_intent("不要保留，删除它")["mandate"]["risk"] == "L2"
