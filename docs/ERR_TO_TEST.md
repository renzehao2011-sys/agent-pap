# 错误 → 测试：哪条错误由谁守着

> 这是 [`ERR_TO_GATE.md`](./ERR_TO_GATE.md) 的补充。
> 门禁那张表管**独立命令**（`run.sh` 里的），这张管 **pytest 测试**。

## 为什么不都做成门禁

2026-12-06 的 T16 已经决定过：**全写会让门禁繁杂，没人看等于没有**。
2026-12-10 复查确认：当时那 9 条「只有测试」的 S0/S1 错误**功能上已经守着了**——
`pytest` 是第 18 道门禁，红了 `run.sh` 就红。

**真正的问题不是「没门禁」，是「测试挂了看不出是哪条错误复发了」。**
几百个测试里某个断言炸了，得翻日志才知道它对应哪个历史错误。

所以有了这张表 + `tests/err_registry.py`。

## 两条判据（由 `tests/test_err_registry.py` 强制）

1. 表里写的**文件**必须存在
2. 表里写的**测试函数**必须真的在那个文件里

第 2 条是关键：只查文件不够 —— 测试改名后表还指着旧名字，
等于「登记了但没人守」，**比不登记更糟**（因为看起来有人在守）。

## 怎么用

测试挂了之后：

```bash
python3 tools/errlook.py            # 列出全部
python3 tools/errlook.py ERR-007    # 查某一条
```

输出直接给 `pytest` 命令，复制就能复现。

## 当前登记（11 条）

| ERR | 问题 | 守着它的测试 |
|---|---|---|
| 001 | 假信封：NOTE 和结构化字段对不上 | `test_pipeline_note_truth.py::test_pipeline_note_carries_verdict_not_wishful_success` |
| 007 | delta 只传了键没传值 | `test_delta_carries_body_not_key` |
| 009 | 写错函数名被当成「新增」 | `test_wrong_name_caught` |
| 010 | bad_source 原因不回填 | `test_retry_carries_error_reason` |
| 013 | ab 脚本硬编码 + 伪造 | `test_ab_harness.py`（3 条） |
| 017 | 改名后检查器失效但测试仍绿 | `test_import_parser_strips_pap_prefix` |
| 022 | 自陈当自审查 + 假检查 | `test_reporting_done_without_evidence_cannot_proceed` + `test_still_working_with_empty_done_is_fine` |
| 025 | pap 依赖 experiments | `test_pap_never_imports_experiments` + `test_all_pap_modules_importable` |
| 028 | 部分出口未覆盖 | `test_success_path_returns_code_hash` |
| 030 | pipeline --model 的 lambda 用了未定义变量 m | `test_pipeline_note_carries_verdict_not_wishful_success` |
| 031 | golden/repeat.py 的 once() 里 task 未定义 | `test_golden_repeat_rejects_modified_test` |

## 新增错误时

1. 在 `error-dataset` 建 ERR 条目
2. 写对应的测试（**必须能反向验证**：故意改坏 → 测试红）
3. 在 `tests/err_registry.py` 加一行
4. 跑 `pytest tests/test_err_registry.py` 确认登记有效

**不做第 3 步的错误，等于没登记** —— 它会在 `pytest` 里守着，但没人知道是哪条。
