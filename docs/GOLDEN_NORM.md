# 金标设计规范（GOLDEN_NORM）

> [`GOLDEN_SOP.md`](./GOLDEN_SOP.md) 管**流程**（定口径 → 生成/挑战 → 终审）；
> 本文件管**一条金标必须满足的设计约束**。
> 机器检查：`python3 tools/lint_golden.py`（`run.sh` 第 17 道）。

## 1. 文件与字段

判据类金标是一个 JSON（`golden/cases/<id>.json`）：

```json
{
  "id": "gNN_短名",
  "level": "L1 | L2 | L3",
  "task": "给模型的任务",
  "base": {"src/x.py": "起始文件全文"},
  "test": "验收测试源码（pytest）",
  "source": "来源",
  "reference": {"src/x.py": "参考解后的文件全文"}
}
```

| 字段 | 约束 |
|---|---|
| `id` | 与文件名一致，`gNN_小写下划线`；全局唯一 |
| `level` | 只能是 `L1` / `L2` / `L3` |
| `task` | 非空；写清目标，不泄漏测试断言 |
| `base` | 非空；相对路径 → 完整文件内容；不得含 `tests/`、`conftest.py`、`..` |
| `test` | 非空；至少一个 `test_*` 函数；**每个**测试有 assert 且调用被测代码 |
| `source` | 非空；`new` / 生成批次 / 实验来源 |
| `reference` | **新金标必填**；overlay（相对路径 → 完整新内容），可新增文件，但不得碰 `tests/` |

## 2. 硬约束

1. **起始必挂**
   起始 `base` 跑 `test` 必须失败；否则任务不成立。
   装置：`tools/check_base_state.py`（门禁第 5 道）+ `tests/test_golden_health.py`。
2. **参考解必过**
   把 `reference` 叠加到 `base` 上后，测试必须全过。
   装置：`tools/lint_golden.py`（对新金标强制 `reference`，并在临时目录实际跑 pytest）。
3. **测试不可被解改**
   解只能改 `base` 里的生产代码；`test` 是判据。`base` / `reference` 不得包含 `tests/`。
   `golden/run.py` 与 `golden/repeat.py` 在运行前后比对测试文件；被改即
   `FAIL(E_TEST_MODIFIED)`。
4. **变异能变红（不要求 100%）**
   相关变异必须被断言杀死；存活变异需区分「等价变异」与「未覆盖变异」。
   装置：`tools/mutation_check.py`（校验 kill rate 的粗筛；不是越高越好）。
5. **确定性与依赖边界**
   测试不得依赖随机、时间、网络、子进程（导入 `random` / `time` / `socket` /
   `requests` / `urllib` / `http` / `subprocess` 等会在 lint 被拒）；运行环境由 harness 固定。
6. **抗硬编码**
   测试必须调用被测代码、每个测试有 assert、禁止 `assert True` / `if False else` /
   `or True`、禁止 skip / xfail；测试文件包含另一套未被任务示例覆盖的输入（人工/评审检查）。
   更深的语义问题（例如实现返回固定值绕过多组输入）由独立审查与 `T20` Q-FP 覆盖。
7. **来源 / 等级 / 口径一致**
   缺 `source`、非法 `level`、空 `task` 直接失败；同一 `id` 不得重复；
   新金标不得与既有金标测同一件事（评审检查）。

## 3. 新条目与历史豁免

- 2026-12-19 之前的 26 条金标没有 `reference`，列在
  `golden/legacy_no_reference.txt`；本规范**不回溯要求**它们。
- **新加的金标**不在 legacy 名单中，必须提供 `reference`，且 `lint_golden` 会实际跑它。
- 删除旧金标时要同步删 legacy 名单，否则 lint 报「过期条目」。

## 4. 机器检查边界（诚实版）

| 约束 | 谁验 | 自动化 |
|---|---|---|
| 字段/路径/id/level/source | `lint_golden` | ✅ |
| 测试有函数/断言/调用、无恒真/skip | `lint_golden` | ✅ |
| 确定性导入范围 | `lint_golden` | ✅ |
| 新金标有 reference 且参考解过 | `lint_golden` | ✅（旧 26 条豁免） |
| 起始必挂 | `check_base_state` + `test_golden_health` | ✅ |
| 变异敏感 | `mutation_check` | ✅（抽样 + kill rate 粗筛） |
| 测试运行期防篡改 | `golden/guard.py` + 两个 golden runner | ✅ |
| 抗硬编码的语义部分、是否测同一件事 | 独立审查 / Q-FP | 人工 + T20 |
| 需求双向追溯 | `GOLDEN_SOP` 机器验证 | 人工（尚未自动化） |
