# T9 · v2.0 引导提问分版

> 2026-12-19。目标：任务有歧义时先问清楚再动手；没有歧义时行为与现在完全一致。
> 当前只落了 v1（answer 锚点证据），T9 仍是 ◐；D13 的 TTL **值**仍待真实使用数据。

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
| v2 | `IR.ambiguity` + ask 状态机 + 问题/答案落盘 + `need` 缺号 + runner 不启动 | 默认无 ambiguity 行为不变；≤3 问；答案有 claim |
| v3 | 无人值守 `ASSUME` + `ASK_QUEUE.md`；接 T15；D13 值标定后移除阻塞 | 真实长跑可降级不阻塞 |

## v1 验收（已落）

- [x] `REQUIREMENTS.md` 段落解析；嵌套标题归父段。
- [x] `claims.evidence_hash(root, ["REQUIREMENTS.md#A1"])` 只哈希 A1。
- [x] `answer` 证据有 files 时为 BACKED，不进 ttl due；改 A2 不降 A1。
- [x] 改 A1 后 sweep 只把 A1 降 STALE。

## 仍未做

- `IR.ambiguity` 字段和 runner 启动前拦截。
- 提问任务与问答状态机；`REQUIREMENTS.md` 写入器 / `ASK_QUEUE.md`。
- D13 的 `claims.ttl_steps` 数值标定。
