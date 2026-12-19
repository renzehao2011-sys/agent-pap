"""T7 v1.7.1：historian 契约、一次 repair、fail-closed 与 §C 可回溯。"""
from __future__ import annotations

import json

import pytest

from pap import historian as H
from pap.context import ContextArchive, render_compartment


def _valid(p1="full detail", p2="essentials", p3="state", p4="gist",
           importance=70, facts=None, events=None) -> str:
    return json.dumps({
        "summary": {"p1": p1, "p2": p2, "p3": p3, "p4": p4},
        "importance": importance,
        "facts": [] if facts is None else facts,
        "events": [] if events is None else events,
    })


def test_parse_historian_output_and_clamp():
    d = H.parse_historian_output(_valid(
        importance=150,
        facts=[{"category": "CONSTRAINTS", "content": "接口别动"}, "plain fact"],
        events=["tried X", "", 3],
    ))
    assert d.tiers["p1"] == "full detail"
    assert d.importance == 100
    assert d.facts == (("CONSTRAINTS", "接口别动"), ("", "plain fact"))
    assert d.events == ("tried X",)
    assert H.parse_historian_output(_valid(importance=-1)).importance == 0


def test_parse_missing_tier_or_bad_json_fails():
    body = json.loads(_valid())
    body["summary"].pop("p3")
    with pytest.raises(H.HistorianOutputError, match="p3"):
        H.parse_historian_output(json.dumps(body))
    with pytest.raises(H.HistorianOutputError, match="JSON"):
        H.parse_historian_output("not json at all")


def test_run_historian_repairs_once_and_sums_usage():
    seen: list[str] = []

    def call(_system, user, _max_tokens):
        seen.append(user)
        if len(seen) == 1:
            return {"text": "not json", "tokens_in": 10, "tokens_out": 2}
        return {"text": _valid(), "tokens_in": 11, "tokens_out": 7}

    run = H.run_historian("§E1§ raw", call)
    assert run.ok and run.attempts == 2
    assert run.tokens_in == 21 and run.tokens_out == 9
    assert "PREVIOUS RESPONSE" in seen[1]


def test_run_historian_fails_closed_after_two_attempts():
    def call(_system, _user, _max_tokens):
        return {"text": "still not json", "tokens_in": 1, "tokens_out": 1}

    run = H.run_historian("span", call)
    assert not run.ok
    assert run.draft is None
    assert run.attempts == 2
    assert "invalid-output" in run.reason


def test_call_error_is_reported_not_retried():
    calls = []

    def call(_system, _user, _max_tokens):
        calls.append(1)
        raise RuntimeError("network down")

    run = H.run_historian("span", call)
    assert not run.ok and run.attempts == 1
    assert run.reason.startswith("call-error")
    assert len(calls) == 1


def test_compact_with_historian_mutates_only_after_success():
    a = ContextArchive()
    e1 = a.add("observation", "RAW-ONE", key="src/a.py")
    e2 = a.add("observation", "RAW-TWO", key="src/b.py")
    bad = lambda _s, _u, _m: {"text": "not json"}
    failed = H.compact_with_historian(a, [e1, e2], bad)
    assert not failed.ok
    assert a.compartments() == []
    assert a.entry(e1).state == a.entry(e2).state == "live"
    assert a.expand(e1) == "RAW-ONE"

    good = lambda _s, _u, _m: {
        "text": _valid(facts=[{"category": "CONSTRAINTS", "content": "原始在库"}],
                       events=["tried"]),
        "tokens_in": 5, "tokens_out": 9,
    }
    ok = H.compact_with_historian(a, [e1, e2], good, created=12)
    assert ok.ok and ok.compartment_id == 1
    comp = a.compartments()[0]
    assert comp.covered == (e1, e2)
    assert comp.tiers["p4"] == "gist"
    assert comp.facts == (("CONSTRAINTS", "原始在库"),)
    assert comp.events == ("tried",)
    assert a.entry(e1).state == "compacted"
    assert a.expand(e1) == "RAW-ONE"
    transcript = a.expand("§C1§")
    assert "RAW-ONE" in transcript and "RAW-TWO" in transcript
    rendered = render_compartment(comp, now=12)
    assert "facts:" in rendered and "events:" in rendered


def test_historian_compartment_round_trips():
    a = ContextArchive()
    e1 = a.add("observation", "RAW", key="src/a.py")
    good = lambda _s, _u, _m: {"text": _valid(facts=[{"category": "ARCHITECTURE",
                                                      "content": "L2/L4"}])}
    assert H.compact_with_historian(a, [e1], good).ok
    b = ContextArchive.from_dict(a.to_dict())
    assert b.compartments()[0].facts == (("ARCHITECTURE", "L2/L4"),)
    assert b.expand("§C1§") == a.expand("§C1§")
