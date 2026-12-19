# T9 · v2.0 引导提问分版

> 2026-12-19。目标：任务有歧义时先问清楚再动手；没有歧义时行为与现在完全一致。
> 当前已落 v1（answer 锚点证据）+ v2.0（clarify/need/runner guard/headless）
> + v3 的 planner questioner 模块；T9 仍是 ◐；T15 接线与 D13 的 TTL 值仍待。

## 边界

**做**：`ask` 类任务、`REQUIREMENTS.md` 编号 `A1/A2…`、`need: [A1]` 引用、
答案进 claims 的 `answer` 证据、无人回答时降级为 `ASSUME` + `ASK_QUEUE.md`。

**不做**：自动猜需求；把开放问题塞给用户；没有 `ambiguity` 时改变既有行为。

## 四条硬约束

1. 问题必须锚定可判定选项，最多 3 个，必须有一个「都不对，我直接说」。
2. 答案落 `REQUIREMENTS.md` 的编号段；任务用 `need: [A1]` 引用；缺号可见。
3. `answer` 证据只绑 `REQUIREMENTS.md#A3` 这一段，不绑整份文件。
   改 A4 不能把 A3 降 STALE；改 A3 才降。
4. 无人回答时必须降级为 `ASSUME`（带默认值 + 影响哪几步），不能阻塞长跑；
   `IR.ambiguity` 非空时 runner 不启动。

## 为什么 v1 先做锚点证据

D13 的「值」等真实使用历史，但 `answer` 证据链的**机制**可以现在修：
`evidence_hash` 已经支持 `path#anchor`，answer 绑段后不再是每步 UNBACKED、
被 `audit` C4 打回。这个修复是 T9 v2 的前提，也直接修 D13 记录里的
「answer 证据链路」问题。

## 版本

| 版本 | 内容 | 出口 |
|---|---|---|
| v1（本次） | `pap/requirements.py`（A 编号解析）；`claims.evidence_hash` 支持 `path#anchor`；`answer` 证据类型；A4 变不改 A3、A3 变才 STALE 的测试 | 测试覆盖；不伪造 D13 值 |
| v2 | `IR.ambiguity` + ask 状态机 + 问题/答案落盘 + `need` 缺号 + runner 不启动 + 无人值守 `ASSUME`/`ASK_QUEUE.md` | 默认无 ambiguity 行为不变；≤3 问；答案有 claim；无回答器可降级 |
| v3 | planner questioner 模块已落（`pap/questioner.py`）；T15 接线 + D13 值标定待做 | 真实长跑可降级不阻塞；问题生成可评估 |

## v2.0 实施清单（已落）

- `pap/clarify.py`：`Question`/`ClarifyResult`；校验最多 3 问、字段、选项、默认值、
  自由文本兜底；`clarify(ir, root, conn, answerer=..., allow_assume=...)`。
- `REQUIREMENTS.md` 写入：`## A<n>` 段、问题/字段/选项/默认/回答/来源/影响；
  回答写回后生成 `answer` claim（`REQUIREMENTS.md#A<n>` 锚点）。
- 复用：已有 BACKED answer claim 不重复问；STALE 才重新问。
- 无回答器且 `allow_assume=True`：默认值写回答，来源 `ASSUME`，并写 `ASK_QUEUE.md`。
- `need: [A1,A3]`：任务里的引用必须在 clarify 后都有回答/假设； runner 缺号不启动。
- `runner.drive`：`ir.ambiguity` 非空直接 `E_AMBIGUITY`，不调模型；`ir.need`
  缺对应 `requirements` 直接 `E_NEED_MISSING`。
- `build_user`：已解析的 `requirements=` 进入 user 段，system 字节不动。
- 测试全部用 stub answerer，不调真模型；默认无 ambiguity/need 行为不变。

## v1 验收（已落）

- [x] `REQUIREMENTS.md` 段落解析；嵌套标题归父段。
- [x] `claims.evidence_hash(root, ["REQUIREMENTS.md#A1"])` 只哈希 A1。
- [x] `answer` 证据有 files 时为 BACKED，不进 ttl due；改 A2 不降 A1。
- [x] 改 A1 后 sweep 只把 A1 降 STALE。

## 仍未做

- T15 把 clarify 状态机接进 driver；`need` 作为计划任务的依赖检查。
- T15/planner 调用 `questioner.propose_ambiguity` 的接线（模块已提供 API）。
- D13 的 `claims.ttl_steps` 数值标定。

## v3 questioner 模块（已落）

- `pap/questioner.py`：`propose_ambiguity(task, root, call=..., paths=..., model=...)`
  从任务、源码锚点和已有 `REQUIREMENTS.md` 生成最多 3 个结构化候选问题。
- 输出先由 `clarify.parse_questions` 校验（字段、选项、默认值、自由文本兜底）；
  模型不给 `id` 时不提前分配，留给 clarify 按现有编号分配。
- 无真模型测试用注入 `call`；输出非法 JSON 或契约不满足时抛
  `QuestionerOutputError`，不写 REQUIREMENTS、不启动 runner。
- 问题生成默认使用 compiler 档模型；本身不改 runner/默认无 ambiguity 行为。
- 测试：`tests/test_questioner.py`（契约、仓库上下文、空 ambiguity、串联 clarify）。
