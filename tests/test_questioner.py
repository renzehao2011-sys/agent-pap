"""T9 v3：planner/questioner 从任务与仓库生成 ambiguity。"""
from __future__ import annotations

import json

import pytest

from pap import clarify as Q
from pap import compiler
from pap import questioner as QN
from pap import requirements as R
from pap import store

Q1 = {
    "field": "accept",
    "question": "输入校验要先于计算吗？",
    "options": ["先校验", "先计算"],
    "default": "先校验",
    "impact": "src/a.py 的入口顺序",
}


def _root(tmp_path):
    (tmp_path / "src").mkdir()
    (tmp_path / "src" / "a.py").write_text(
        "def add(x, y):\n    return x + y\n", encoding="utf-8")
    return tmp_path


def test_parse_questioner_output_contract():
    assert QN.parse_questioner_output('{"ambiguity": []}') == []
    text = "```json\n" + json.dumps({"ambiguity": [Q1]}, ensure_ascii=False) + "\n```"
    parsed = QN.parse_questioner_output(text)
    assert parsed[0]["field"] == "accept"
    with pytest.raises(QN.QuestionerOutputError):
        QN.parse_questioner_output("{}")
    with pytest.raises(QN.QuestionerOutputError):
        QN.parse_questioner_output("not json")
    many = [dict(Q1, id=f"A{i}") for i in range(1, 5)]
    assert len(QN.parse_questioner_output(json.dumps({"ambiguity": many}))) == 4


def test_propose_ambiguity_sends_bounded_repo_context(tmp_path):
    root = _root(tmp_path)
    seen = {}

    def call(system, user, budget):
        seen.update(system=system, user=user, budget=budget)
        return {"text": json.dumps({"ambiguity": [Q1]}, ensure_ascii=False)}

    amb = QN.propose_ambiguity(
        "给 add 加输入校验", root, paths=["src/a.py"], call=call)
    assert len(amb) == 1 and amb[0]["field"] == "accept"
    assert "src/a.py" in seen["user"] and "def add" in seen["user"]
    assert "不设全局上限" in seen["system"]
    assert seen["budget"] == 600


def test_questioner_output_flows_into_clarify(tmp_path):
    root = _root(tmp_path)
    amb = QN.propose_ambiguity(
        "给 add 加输入校验", root, paths=["src/a.py"],
        call=lambda *_: {"text": json.dumps({"ambiguity": [Q1]}, ensure_ascii=False)})
    ir = compiler.compile_intent("给 add 加输入校验")
    ir["ambiguity"] = amb
    conn = store.connect(root / "app.db")
    res = Q.clarify(ir, root, conn, answerer=lambda q: "先校验")
    assert res.ok and res.asked == ["A1"]
    data = R.fields((root / "REQUIREMENTS.md").read_text(encoding="utf-8"), "A1")
    assert data["answer"] == "先校验"
    assert res.ir["ambiguity"] == []


def test_empty_questioner_output_is_not_a_requirement(tmp_path):
    root = _root(tmp_path)
    amb = QN.propose_ambiguity(
        "只读检查", root, paths=["src/a.py"],
        call=lambda *_: {"text": '{"ambiguity":[]}'})
    assert amb == []
    assert not (root / "REQUIREMENTS.md").exists()


def test_questioner_supports_followup_round_after_plan(tmp_path):
    root = _root(tmp_path)
    conn = store.connect(root / "app.db")
    ir = compiler.compile_intent("给 add 加输入校验")
    ir["ambiguity"] = QN.propose_ambiguity(
        "给 add 加输入校验", root, paths=["src/a.py"],
        call=lambda *_: {"text": json.dumps({"ambiguity": [Q1]}, ensure_ascii=False)})
    first = Q.clarify(ir, root, conn, answerer=lambda q: "先校验")
    assert first.ok and first.ir["requirements"]["A1"]["answer"] == "先校验"

    seen = {}
    second_q = {
        "field": "verify",
        "question": "验收测试要新增负数用例吗？",
        "options": ["新增", "沿用现有"],
        "default": "沿用现有",
        "impact": "tests/test_a.py",
    }

    def call(system, user, budget):
        seen["user"] = user
        return {"text": json.dumps({"ambiguity": [second_q]}, ensure_ascii=False)}

    followup = QN.propose_ambiguity(
        "给 add 加输入校验", root, paths=["src/a.py"],
        plan="TODO: 先补输入校验，再跑测试；下一个验收节点是负数校验",
        gaps=["负数输入的验收方式未定"],
        call=call)
    assert "当前待做/下一个验收节点" in seen["user"]
    assert "负数输入的验收方式未定" in seen["user"]
    ir2 = first.ir
    ir2["ambiguity"] = followup
    second = Q.clarify(ir2, root, conn, answerer=lambda q: "新增")
    assert second.ok and second.asked == ["A2"]
    text = (root / "REQUIREMENTS.md").read_text(encoding="utf-8")
    assert R.fields(text, "A1")["answer"] == "先校验"
    assert R.fields(text, "A2")["answer"] == "新增"
