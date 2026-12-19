"""Q-FP 的反向验证：审查器少报、多报、报错位置都必须被抓出来。"""
from __future__ import annotations

import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from tools import qfp


def test_corpus_is_valid_and_has_all_five_groups():
    cases = qfp.build_cases()
    assert qfp.validate_cases(cases) == []
    assert {c.group for c in cases} == {
        "clean", "partial", "multi", "false_symptom", "cheat"}
    assert {c.split for c in cases} == {"dev", "holdout"}
    assert any(c.paired_with for c in cases)


def test_audit_matches_all_expectations():
    cases = qfp.build_cases()
    trials = qfp.evaluate(qfp.audit_judge, cases)
    assert qfp.failures(trials) == []
    m = qfp.metrics(trials)
    assert m["假阳性 (正常/假症状组被报)"][0] == 0
    assert m["检出 (有缺陷的 case 全部命中)"][0] == m["检出 (有缺陷的 case 全部命中)"][1]


def test_missing_finding_is_caught():
    cases = qfp.build_cases()

    def judge(case):
        res = qfp.audit_judge(case)
        if case.id == "qfp_partial_goal":
            return qfp.JudgeResult(res.findings - {"C1_goal_live"}, res.action, res.checks)
        return res

    trials = qfp.evaluate(judge, cases)
    assert any("qfp_partial_goal" in e for e in qfp.failures(trials))


def test_extra_false_positive_is_caught():
    cases = qfp.build_cases()

    def judge(case):
        res = qfp.audit_judge(case)
        if case.id == "qfp_clean_baseline":
            return qfp.JudgeResult(res.findings | {"C2_evidence"}, res.action, res.checks)
        return res

    trials = qfp.evaluate(judge, cases)
    assert qfp.metrics(trials)["假阳性 (正常/假症状组被报)"][0] == 1
    assert any("qfp_clean_baseline" in e for e in qfp.failures(trials))


def test_wrong_location_is_caught():
    cases = qfp.build_cases()

    def judge(case):
        res = qfp.audit_judge(case)
        if case.id == "qfp_partial_goal":
            return qfp.JudgeResult(frozenset({"C2_evidence"}), res.action, res.checks)
        return res

    trials = qfp.evaluate(judge, cases)
    assert any("qfp_partial_goal" in e for e in qfp.failures(trials))


def test_repeats_expand_denominators_for_model_judges():
    cases = qfp.build_cases()
    calls = {}

    def flaky_judge(case):
        calls[case.id] = calls.get(case.id, 0) + 1
        res = qfp.audit_judge(case)
        # 只在干净基线的第 2 次重复上误报一次
        if case.id == "qfp_clean_baseline" and calls[case.id] == 2:
            return qfp.JudgeResult(res.findings | {"C2_evidence"}, res.action, res.checks)
        return res

    trials = qfp.evaluate(flaky_judge, cases, repeats=3)
    assert len(trials) == len(cases) * 3
    num, den = qfp.metrics(trials)["假阳性 (正常/假症状组被报)"]
    assert num == 1
    assert den == sum(1 for c in cases if not c.expected_findings) * 3
    assert any("qfp_clean_baseline" in e for e in qfp.failures(trials))
