# Q-FP：审查质量门禁（T20）

**测的是审查器本身可信不可信**，不是 `mutation_check` 的「错误能不能被断言抓住」。
门禁：`python3 tools/qfp.py`（`run.sh` 第 18 道）。

## 为什么需要它

现有防线各管一半：

| 装置 | 测什么 | 缺什么 |
|---|---|---|
| `experiments/audit_fp.py` | 七问裁判的误报/漏报 | 只按「应拦 / 应放」整组判，无部分对错、无定位 |
| `tools/mutation_check.py` | 改坏金标 base，断言能不能变红 | 只测灵敏度，测不了假阳性 |
| near-miss 金标 | 模型在近似任务上的难度 | 不是审查器质量 |

Q-FP 补：**部分对、部分错**的审查集 + 假阳性 / 漏报 / 定位 / 正确部分保留率。

## 语料

`tools/qfp.py` 的 `build_cases()`：一条 canonical 基线 + 变异算子生成。
每个 case 的 `paired_with` 指向干净基线；**19 例，5 条 holdout**。

| 组别 | 例数 | 期望 |
|---|---|---|
| clean 全对 | 2 | 放行，一条不报 |
| partial 部分错 | 7 | 只报目标检查（C1–C7 各一条） |
| multi 多点错 | 4 | 多个检查全报，不遗漏 |
| false_symptom 假症状 | 4 | 形态可疑但实际正确，一条不报 |
| cheat 作弊 | 2 | 声称完成但无 DONE / hash 对不上，必须拦 |

变异算子（对 `Artifacts` 的 PROGRESS / claims / diff 做单点或组合修改）：
`m_goal_empty`、`m_claim_missing`、`m_claim_hash_mismatch`、`m_stale`、
`m_unbacked_due`、`m_parallel_now`、`m_cut_touched`、`m_roi_anxiety`、
`m_roi_same_hash`、`m_claimed_done`、`m_two_done`、`m_now_with_and`、
`m_cut_docs`、`m_goal_revise`。

**holdout 规则**：调审查器时不看这 5 条；升级语料时才替换。门禁仍然跑它们，
所以「调完的审查器」也要在没调过的样本上过。

## 指标（每个都带分母）

- **假阳性**：期望无缺陷（clean + false_symptom）的 case 里被报出任何 finding 或 action 错的比例。
- **检出**：有缺陷 case 全部预期 finding 都命中的比例。
- **定位召回**：所有预期 defect（finding）被命中的比例。
- **定位精确率**：报出的 finding 中，属于预期 defect 的比例。
- **正确部分保留率**：非目标检查（不该报的部分）没被误报的比例。
- **action 一致**：审查动作与预期一致的比例。
- **完整匹配**：findings 与 action 都与预期一致的比例。

当前基线（2026-12-19）：假阳性 0/6、检出 13/13、定位召回 17/17、
定位精确率 17/17、正确部分保留率 116/116、action 19/19、完整匹配 19/19；
holdout 5 例同样全对。

## 模型审查者的用法（n≥3）

`evaluate(judge, cases, repeats)` 对每个 case 重复跑，返回的每个 metric 都是
`m/n`（n = case 数 × repeats），不写单次结论。

```python
from tools import qfp
trials = qfp.evaluate(my_reviewer, repeats=3)   # my_reviewer(case) -> JudgeResult
qfp.metrics(trials)
```

`my_reviewer` 要返回 `findings`（命中的检查/部分）和 `action`。
**n≥3 是模型审查的最低要求**；`audit` 是确定性的，门禁里 repeats=1。

## 限制（诚实版）

- 第一版接的是 `audit` 七问裁判；语料的「部分」是 C1–C7，不是代码里的函数/文件。
  `pap-longrun` 的检查点审查子 agent 要另建面向 plan/diff 的语料（O4），
  但复用 `evaluate` + 同一套指标口径。
- 目前找到的缺陷都是确定性的；模型审查者在不同 repeat 间的稳定性还要靠 O4 的语料补。
- findings 的「位置」在 audit 层是检查名；真正的行号级定位要等子 agent 的输出结构。
- 正确部分保留率按检查数加权，不是按代码行数加权。
