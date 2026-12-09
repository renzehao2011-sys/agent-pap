"""错误 → 测试的映射表（ERR-011 之后的改进）。

## 为什么不是「把每条错误做成一道门禁」

2026-12-06 的 T16 已经决定过：**全写会让门禁繁杂，没人看等于没有**。
2026-12-10 复查：那 9 条「只有 pytest 测试」的 S0/S1 错误，
**功能上已经守着了**（pytest 是第 18 道门禁，红了 run.sh 就红）。

真正的问题不是「没门禁」，是「**失败了看不出是哪条错误复发了**」：
380 个测试里某个断言炸了，得翻日志才知道它对应哪个历史错误。

## 所以这张表解决什么

把「哪条错误由哪个测试守着」**显式写下来**，并加一条测试保证：
**表里写的测试必须真实存在**。

这样：
1. 测试挂了 → 查这张表，知道是哪条错误复发
2. 有人删测试 → `test_err_registry` 立刻红（表里指向不存在的测试）
3. 新错误入库 → 加一行就是登记，不用改 run.sh

## 与 `docs/ERR_TO_GATE.md` 的分工

| | 管什么 |
|---|---|
| `ERR_TO_GATE.md` | 哪些错误做成了**独立门禁**（run.sh 里的命令） |
| 本文件 | 哪些错误由 **pytest 测试**守着（详细到测试函数名） |

两者互补：门禁是「跑得快、看得见」，测试是「覆盖细、能定位」。
"""
from __future__ import annotations

#: ERR 编号 → {问题, 守护的测试（文件::函数）}
#: 只登记 S0/S1 且**没有**独立门禁的那些 —— 有门禁的查 ERR_TO_GATE.md。
ERR_TO_TESTS: dict[str, dict] = {
    "ERR-001": {
        "问题": "假信封：NOTE 里写的东西和结构化字段对不上",
        "tests": [
            "tests/test_envelope.py::test_banned_prose_rejected",
            "tests/test_envelope.py::test_parse_roundtrip",
            "tests/test_envelope.py::test_meta_prefix_reads_six_without_body",
        ],
    },
    "ERR-007": {
        "问题": "delta 只传了键没传值",
        "tests": ["tests/test_context_hygiene.py::test_delta_carries_body_not_key"],
    },
    "ERR-009": {
        "问题": "写错函数名被当成「新增函数」静默通过",
        "tests": ["tests/test_wrong_func_name.py::test_wrong_name_caught"],
    },
    "ERR-010": {
        "问题": "bad_source 的原因不回填，模型只能盲猜",
        "tests": [
            "tests/test_context_hygiene.py::test_obs_has_no_internal_keys",
        ],
    },
    "ERR-013": {
        "问题": "ab 脚本硬编码函数名 + 伪造结果",
        "tests": [
            "tests/test_ab_harness.py::test_extract_code_prefers_code_block_over_noise",
            "tests/test_ab_harness.py::test_apply_and_test_rejects_wrong_spec",
            "tests/test_ab_harness.py::test_apply_and_test_rejects_empty",
        ],
    },
    "ERR-017": {
        "问题": "模块改名（进 pap/ 包）后检查器失效但测试仍绿",
        "tests": [
            "tests/test_layer_boundary.py::test_import_parser_strips_pap_prefix",
        ],
    },
    "ERR-022": {
        "问题": "把「结构化自陈」当成「自审查」，还配了假检查",
        "tests": [
            "tests/test_audit.py::test_goal_drift_asks_me",
            "tests/test_audit.py::test_parallel_hallucination_narrows",
        ],
    },
    "ERR-025": {
        "问题": "依赖倒挂：A 层 import B 层",
        "tests": [
            "tests/test_layer_boundary.py::test_a_layer_does_not_import_b_layer",
            "tests/test_layer_boundary.py::test_b_layer_is_optional",
        ],
    },
    "ERR-028": {
        "问题": "改动只覆盖部分出口，测试全绿但主路径一次没生效",
        "tests": [
            "tests/test_code_hash_roi.py::test_none_is_not_false",
            "tests/test_code_hash_roi.py::test_code_changing_true_when_two_hashes",
        ],
    },
}


def lookup(err: str) -> list[str]:
    """这条错误由哪些测试守着。"""
    return list(ERR_TO_TESTS.get(err, {}).get("tests", []))


def all_entries() -> list[tuple[str, str, str]]:
    """(err, 问题, 测试) 的扁平列表，便于打印。"""
    out = []
    for err, info in sorted(ERR_TO_TESTS.items()):
        for t in info["tests"]:
            out.append((err, info["问题"], t))
    return out
