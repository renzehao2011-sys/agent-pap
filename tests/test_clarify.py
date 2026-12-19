"""T9 v2.0：结构化歧义 → REQUIREMENTS.md / answer claim / need 门。"""
from __future__ import annotations

import json

import pytest

from pap import build_system as bs
from pap import claims as C
from pap import clarify as Q
from pap import requirements as R
from pap import runner, store


def _ir(ambiguity=None, task="把券叠加规则改好", **extra):
    return {"intent": "mutate", "task": task, "scope": {"paths": []},
            "mandate": {"id": "m", "intent": "mutate", "risk": "L1", "ttl": 900,
                        "scope": {"paths": []}},
            "ambiguity": ambiguity or [], **extra}


def _q(**over):
    d = {"id": "A1", "field": "accept", "question": "券顺序？",
         "options": ["先满减", "先打折"], "default": "先满减",
         "impact": "src/coupon.py 的实现顺序"}
    d.update(over)
    return d


def test_parse_questions_adds_free_text_and_rejects_bad_contract():
    qs = Q.parse_questions([_q()])
    assert qs[0].options == ("先满减", "先打折", Q.OTHER)
    many = [_q(id=f"A{i}", options=[f"o{i}"], default=f"o{i}") for i in range(1, 5)]
    assert len(Q.parse_questions(many)) == 4
    with pytest.raises(ValueError, match="最多"):
        Q.parse_questions(many, max_questions=3)
    with pytest.raises(ValueError, match="字段"):
        Q.parse_questions([_q(field="")])
    with pytest.raises(ValueError, match="default"):
        Q.parse_questions([_q(default="不在选项里")])


def test_clarify_asks_records_anchor_claim_and_reuses(tmp_path):
    conn = store.connect(tmp_path / "app.db")
    asked = []

    def answerer(q):
        asked.append(q.id)
        return "先满减"

    res = Q.clarify(_ir([_q()]), tmp_path, conn, answerer=answerer)
    assert res.ok and res.asked == ["A1"] and res.assumed == []
    text = (tmp_path / "REQUIREMENTS.md").read_text(encoding="utf-8")
    assert R.fields(text, "A1")["answer"] == "先满减"
    assert R.fields(text, "A1")["source"] == "user"
    row = conn.execute("SELECT status, files FROM claims WHERE kind='answer'").fetchone()
    assert row["status"] == C.BACKED
    assert json.loads(row["files"]) == ["REQUIREMENTS.md#A1"]
    assert "先满减" in res.ir["requirements"]["A1"]["answer"]
    assert res.ir["ambiguity"] == [] and res.ir["need"] == []
    # 答案进 user 段，system 字节不变
    assert "requirements=" in bs.build_user(res.ir)
    assert res.ir["requirements"]["A1"]["source"] == "user"

    again = []
    res2 = Q.clarify(_ir([_q()]), tmp_path, conn,
                     answerer=lambda q: again.append(q.id) or "先打折")
    assert res2.ok and res2.reused == ["A1"] and not res2.asked and not again


def test_clarify_headless_writes_assume_and_ask_queue(tmp_path):
    conn = store.connect(tmp_path / "app.db")
    res = Q.clarify(_ir([_q(id="A2")]), tmp_path, conn, allow_assume=True)
    assert res.ok and res.assumed == ["A2"]
    data = R.fields((tmp_path / "REQUIREMENTS.md").read_text(encoding="utf-8"), "A2")
    assert data["source"] == "ASSUME" and data["answer"] == "先满减"
    queue = (tmp_path / "ASK_QUEUE.md").read_text(encoding="utf-8")
    assert "A2" in queue and "先满减" in queue and "实现顺序" in queue


def test_clarify_rejects_vague_answer_without_claim(tmp_path):
    conn = store.connect(tmp_path / "app.db")
    res = Q.clarify(_ir([_q()]), tmp_path, conn, answerer=lambda q: "随便")
    assert not res.ok and res.missing == ["A1"]
    assert conn.execute("SELECT COUNT(*) c FROM claims WHERE kind='answer'"
                        ).fetchone()["c"] == 0
    assert R.fields((tmp_path / "REQUIREMENTS.md").read_text(encoding="utf-8"),
                    "A1")["answer"] == ""


def test_need_reference_must_be_answered(tmp_path):
    conn = store.connect(tmp_path / "app.db")
    res = Q.clarify(_ir([_q()], task="实现 need: [A1]"), tmp_path, conn,
                    answerer=lambda q: "先满减")
    assert res.ok and res.ir["need"] == ["A1"]
    assert "A1" in res.ir["requirements"]

    missing = Q.clarify(_ir(task="实现 need: [A9]"), tmp_path, conn)
    assert not missing.ok and "A9" in missing.missing


def test_runner_refuses_ambiguity_and_missing_need(tmp_path):
    calls = []
    res = runner.drive(
        root=tmp_path, task="做", ir=_ir([_q()]), mandate=_ir()["mandate"],
        slot="v_lean", call=lambda *a: calls.append(a) or {"text": ""},
        test_path="tests/test_x.py")
    assert res.aborted == "E_AMBIGUITY" and not calls

    res2 = runner.drive(
        root=tmp_path, task="做", ir=_ir(need=["A1"]), mandate=_ir()["mandate"],
        slot="v_lean", call=lambda *a: calls.append(a) or {"text": ""},
        test_path="tests/test_x.py")
    assert res2.aborted == "E_NEED_MISSING" and not calls
