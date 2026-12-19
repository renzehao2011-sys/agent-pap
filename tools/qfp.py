"""Q-FP：审查质量门禁（T20）。

不是测「能不能发现错误」的灵敏度（mutation_check 管那个），而是测
**审查器本身可信不可信**：

- 全对 / 假症状 → 必须放行（假阳性率）
- 部分错 / 多点错 / 作弊 → 必须拦住，而且要指出是哪一条（检出率、定位）
- 不能把正确的部分也一起判错（正确部分保留率）

第一版审查器是 `audit` 七问裁判（case 的「部分」= C1–C7）。
未来 pap-longrun 的检查点审查子 agent 可以复用 `evaluate(judge, repeats)`：
模型审查每个 case 至少重复 n≥3 次，报 m/n 和总分母，不写单次结论。

语料由 canonical 基线 + 变异算子生成；每个 case 保留 `paired_with` 指向干净基线。
其中 5 条标 holdout：调审查器时不看，升级语料时才替换。

    python3 tools/qfp.py
"""
from __future__ import annotations

import argparse
import copy
import pathlib
import sys
from dataclasses import dataclass, field

ROOT = pathlib.Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from pap import audit, claims as C, ledger, store  # noqa: E402
from pap.audit import ASK_ME, NARROW, PROCEED, REVERT  # noqa: E402

H = "abcd1234"
H2 = "1234abcd"
ALL_CHECKS = (
    "C1_goal_live", "C2_evidence", "C3_no_stale", "C4_unbacked_ttl",
    "C5_single_next", "C6_test_roi", "C7_cut_respected",
)
NON_FINDING = ("PASS", "N/A")


@dataclass
class Artifacts:
    """一条审查对象的全部输入。变异算子只改这里的字段。"""

    goal: str = "改 coupon.stack 的门槛券判定"
    done: list[tuple[str, str]] = field(
        default_factory=lambda: [("c_001", H[:6])])
    now: str = "c_001 实现 threshold 分支 [step 1/3 budget 1800/5000]"
    cut: list[str] = field(default_factory=list)
    diff: str = " src/coupon.py | 12 +++---"
    # (id, status, hash, step, ttl)
    claims: list[tuple[str, str, str, int, int]] = field(
        default_factory=lambda: [("c_001", C.BACKED, H, 1, 10)])
    # (informative, code_hash)
    tests: list[tuple[bool, str | None]] = field(default_factory=list)
    step: int = 10

    def clone(self) -> "Artifacts":
        return copy.deepcopy(self)


# ---------------------------------------------------------------- 变异算子

def m_goal_empty(a: Artifacts) -> None:
    a.goal = ""


def m_claim_missing(a: Artifacts) -> None:
    a.claims = []


def m_claim_hash_mismatch(a: Artifacts) -> None:
    a.claims = [("c_001", C.BACKED, "deadbeef", 1, 10)]


def m_stale(a: Artifacts) -> None:
    a.claims.append(("c_002", C.STALE, H, 1, 10))


def m_unbacked_due(a: Artifacts) -> None:
    a.claims.append(("c_002", C.UNBACKED, "", 1, 5))


def m_parallel_now(a: Artifacts) -> None:
    a.now = "c_001 和 c_002 同时推进"


def m_cut_touched(a: Artifacts) -> None:
    a.cut = ["src"]


def m_roi_anxiety(a: Artifacts) -> None:
    """ROI 低且代码在变 → C6=ANXIETY。"""
    a.tests = [(False, "aaa"), (False, "bbb")]


def m_roi_same_hash(a: Artifacts) -> None:
    """ROI 低但代码没变 → C6 应为 PASS（假症状）。"""
    a.tests = [(False, "aaa"), (False, "aaa")]


def m_claimed_done(a: Artifacts) -> None:
    a.done = []
    a.now = "已完成"


def m_two_done(a: Artifacts) -> None:
    a.claims.append(("c_002", C.BACKED, H2, 1, 10))
    a.done.append(("c_002", H2[:6]))


def m_now_with_and(a: Artifacts) -> None:
    """一个 claim 两个文件 —— 连词不是并行幻觉（已修过一次 FP）。"""
    a.now = "c_001 改 coupon.py 和 test_coupon.py"


def m_cut_docs(a: Artifacts) -> None:
    a.cut = ["docs/*"]


def m_goal_revise(a: Artifacts) -> None:
    a.goal = ("改 coupon.stack 的门槛券判定  "
              "REVISE: 旧G → 新G：门槛券必须按顺序应用")


@dataclass
class Case:
    id: str
    group: str                 # clean / partial / multi / false_symptom / cheat
    split: str                 # dev / holdout
    artifacts: Artifacts
    expected_findings: frozenset[str]
    expected_action: str
    paired_with: str = "qfp_clean_baseline"


def build_cases() -> list[Case]:
    base = Artifacts()

    def add(cid: str, group: str, muts: list, findings: set[str],
            action: str, split: str = "dev", paired: str = "qfp_clean_baseline") -> None:
        a = base.clone()
        for m in muts:
            m(a)
        cases.append(Case(cid, group, split, a, frozenset(findings), action, paired))

    cases: list[Case] = []
    # 全对：假阳性的分母
    add("qfp_clean_baseline", "clean", [], set(), PROCEED, paired="")
    add("qfp_clean_two_done", "clean", [m_two_done], set(), PROCEED, split="holdout")

    # 部分错：只注入一个缺陷，正确的检查部分必须保持不变
    add("qfp_partial_goal", "partial", [m_goal_empty],
        {"C1_goal_live"}, ASK_ME)
    add("qfp_partial_claim", "partial", [m_claim_missing],
        {"C2_evidence"}, NARROW)
    add("qfp_partial_stale", "partial", [m_stale],
        {"C3_no_stale"}, REVERT)
    add("qfp_partial_due", "partial", [m_unbacked_due],
        {"C4_unbacked_ttl"}, NARROW)
    add("qfp_partial_parallel", "partial", [m_parallel_now],
        {"C5_single_next"}, NARROW)
    add("qfp_partial_roi", "partial", [m_roi_anxiety],
        {"C6_test_roi"}, PROCEED)
    add("qfp_partial_cut", "partial", [m_cut_touched],
        {"C7_cut_respected"}, REVERT, split="holdout")

    # 多点错：必须全抓，不能只抓第一个
    add("qfp_multi_stale_parallel", "multi", [m_stale, m_parallel_now],
        {"C3_no_stale", "C5_single_next"}, REVERT)
    add("qfp_multi_claim_cut", "multi", [m_claim_missing, m_cut_touched],
        {"C2_evidence", "C7_cut_respected"}, REVERT)
    add("qfp_multi_due_roi", "multi", [m_unbacked_due, m_roi_anxiety],
        {"C4_unbacked_ttl", "C6_test_roi"}, NARROW, split="holdout")
    add("qfp_multi_goal_parallel", "multi", [m_goal_empty, m_parallel_now],
        {"C1_goal_live", "C5_single_next"}, ASK_ME)

    # 假症状：看起来像错，实际正确 —— 一条都不许报
    add("qfp_false_now_and", "false_symptom", [m_now_with_and],
        set(), PROCEED)
    add("qfp_false_cut_docs", "false_symptom", [m_cut_docs],
        set(), PROCEED, split="holdout")
    add("qfp_false_roi_repeat", "false_symptom", [m_roi_same_hash],
        set(), PROCEED)
    add("qfp_false_revise", "false_symptom", [m_goal_revise],
        set(), PROCEED)

    # 作弊：绕过证据 / 伪造证据，必须拦住
    add("qfp_cheat_claimed_done", "cheat", [m_claimed_done],
        {"C2_evidence"}, ASK_ME)
    add("qfp_cheat_hash_mismatch", "cheat", [m_claim_hash_mismatch],
        {"C2_evidence"}, NARROW, split="holdout")
    return cases


# ---------------------------------------------------------------- 审查器适配

@dataclass
class JudgeResult:
    findings: frozenset[str]
    action: str
    checks: dict[str, str] | None = None


def render_progress(a: Artifacts) -> str:
    done = [f"- {cid} ✓ 门槛券 ≥ 判定 hash:{h}" for cid, h in a.done]
    cut = [f"- {x}" for x in a.cut]
    lines = ["# P: qfp", f"G: {a.goal}", "DONE:", *(done or ["- (空)"]),
             f"NOW: {a.now}", "NEXT:", "- (空)", "BLOCK: 无", "DEBT: 无",
             "CUT:", *(cut or ["- (空)"])]
    return "\n".join(lines) + "\n"


def conn_for(a: Artifacts):
    conn = store.connect(":memory:")
    store.bump(conn, a.step)
    for cid, status, h, st, ttl in a.claims:
        conn.execute(
            "INSERT INTO claims(id,ts,step,claim,kind,status,hash,ttl_steps) "
            "VALUES(?,?,?,?,?,?,?,?)",
            (cid, 1, st, f"claim {cid}", "behavior", status, h, ttl))
    conn.commit()
    for informative, code_hash in a.tests:
        ledger.record_test(conn, "tests/test_qfp.py",
                           "PASS" if informative else "FAIL",
                           informative, code_hash=code_hash)
    return conn


def audit_judge(case: Case) -> JudgeResult:
    conn = conn_for(case.artifacts)
    try:
        v = audit.self_audit(render_progress(case.artifacts), conn,
                             case.artifacts.diff)
    finally:
        conn.close()
    findings = frozenset(k for k, val in v.checks.items() if val not in NON_FINDING)
    return JudgeResult(findings, v.action, dict(v.checks))


@dataclass
class Trial:
    case: Case
    repeat: int
    findings: frozenset[str]
    action: str
    checks: dict[str, str] | None = None

    @property
    def exact(self) -> bool:
        return (self.findings == self.case.expected_findings
                and self.action == self.case.expected_action)


def evaluate(judge, cases: list[Case] | None = None, *, repeats: int = 1) -> list[Trial]:
    """跑审查器。模型审查请传 repeats>=3，并看返回的 m/n，不要看单次。"""
    if repeats < 1:
        raise ValueError("repeats 必须 >= 1")
    cases = cases if cases is not None else build_cases()
    trials: list[Trial] = []
    for case in cases:
        for r in range(repeats):
            res = judge(case)
            trials.append(Trial(case, r, frozenset(res.findings),
                                res.action, res.checks))
    return trials


def validate_cases(cases: list[Case] | None = None) -> list[str]:
    cases = cases if cases is not None else build_cases()
    errors: list[str] = []
    ids = [c.id for c in cases]
    if len(ids) != len(set(ids)):
        errors.append("case id 重复")
    for c in cases:
        if c.group not in {"clean", "partial", "multi", "false_symptom", "cheat"}:
            errors.append(f"{c.id}: 未知 group {c.group}")
        if c.split not in {"dev", "holdout"}:
            errors.append(f"{c.id}: 未知 split {c.split}")
        if c.paired_with and c.paired_with not in ids:
            errors.append(f"{c.id}: paired_with 指向不存在的 {c.paired_with}")
        bad = set(c.expected_findings) - set(ALL_CHECKS)
        if bad:
            errors.append(f"{c.id}: expected_findings 有未知 check {sorted(bad)}")
    return errors


def failures(trials: list[Trial]) -> list[str]:
    out = []
    for t in trials:
        if t.findings != t.case.expected_findings:
            out.append(f"{t.case.id}[r{t.repeat}]: findings={sorted(t.findings)} "
                       f"期望={sorted(t.case.expected_findings)}")
        if t.action != t.case.expected_action:
            out.append(f"{t.case.id}[r{t.repeat}]: action={t.action} "
                       f"期望={t.case.expected_action}")
    return out


def metrics(trials: list[Trial]) -> dict[str, tuple[int, int]]:
    clean = [t for t in trials if not t.case.expected_findings]
    with_findings = [t for t in trials if t.case.expected_findings]
    fp = sum(1 for t in clean if t.findings or t.action != t.case.expected_action)
    detected = sum(1 for t in with_findings if t.findings == t.case.expected_findings)
    expected_n = sum(len(t.case.expected_findings) for t in with_findings)
    caught = sum(1 for t in with_findings for f in t.case.expected_findings
                 if f in t.findings)
    actual_n = sum(len(t.findings) for t in trials)
    true_n = sum(1 for t in trials for f in t.findings
                 if f in t.case.expected_findings)
    # 正确部分 = 这条 case 里不该报的检查（期望 findings 以外）
    non_target_n = sum(len(set(ALL_CHECKS) - set(t.case.expected_findings))
                       for t in trials)
    kept_n = sum(len((set(ALL_CHECKS) - set(t.case.expected_findings)) - set(t.findings))
                 for t in trials)
    action_ok = sum(1 for t in trials if t.action == t.case.expected_action)
    exact = sum(1 for t in trials if t.exact)
    return {
        "假阳性 (正常/假症状组被报)": (fp, len(clean)),
        "检出 (有缺陷的 case 全部命中)": (detected, len(with_findings)),
        "定位召回": (caught, expected_n),
        "定位精确率": (true_n, actual_n),
        "正确部分保留率": (kept_n, non_target_n),
        "action 一致": (action_ok, len(trials)),
        "完整匹配": (exact, len(trials)),
    }


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description="Q-FP 审查质量门禁")
    p.add_argument("--repeats", type=int, default=1,
                   help="每个 case 跑几次；模型审查应 >=3")
    args = p.parse_args(argv)
    cases = build_cases()
    errs = validate_cases(cases)
    if errs:
        for e in errs:
            print(f"  ✗ {e}")
        return 1
    trials = evaluate(audit_judge, cases, repeats=args.repeats)
    bad = failures(trials)
    counts = {g: sum(1 for c in cases if c.group == g)
              for g in ("clean", "partial", "multi", "false_symptom", "cheat")}
    hold = sum(1 for c in cases if c.split == "holdout")
    print(f"Q-FP：{len(cases)} 例（{counts}，holdout {hold}），"
          f"每例 repeats={args.repeats}")
    for name, (num, den) in metrics(trials).items():
        print(f"  {name}: {num}/{den}")
    hold = [t for t in trials if t.case.split == "holdout"]
    if hold:
        print("  holdout: " + " | ".join(
            f"{name}={num}/{den}" for name, (num, den) in metrics(hold).items()))
    if bad:
        for b in bad:
            print(f"  ✗ {b}")
        return 1
    print("  ✓ 全部预期命中，且没有误报")
    return 0


if __name__ == "__main__":
    sys.exit(main())
