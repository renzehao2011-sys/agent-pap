# T23 · DSH 对话上下文宿主适配（spike）

> 目标：把已经在 `agent-pap` runner 内工作的 T7 上下文管理接到真实 DSH 会话；
> 当前 T7 只在 `runner.drive` 自动生效，DSH 对话不会用它。
>
> **用户验收（2026-12-19）**：只要当前 profile 的**每个对话都能用** T23；
> 不要求 sidecar，也不要求做完整 T7 移植。agent-pap 完成后只需做语义对齐，
> 插件保持独立 JS 宿主实现。按这个范围 T23 已 ✅。

## 已确认的宿主接缝（运行中的 DSH 0.3.0-rc.2）

- `agent/pre-step`（waterfall）：拿到 `payload.agent` / `session` / `messages`，
  可以返回替换后的 `messages`，也可在这里做受保护的会话回收。
- `session/event`（emit）：持久日志提交后触发；`tool/result` 事件带 `seq` 与
  原始 `content`，可作为 T7 archive 的来源。
- `session.surface.nodes` + `session.append(..., { surfaceOp: { op: 'replace' },
  sourceEventSeqs })`：可以把旧的 tool/result 节点替换成指针占位符，原文仍
  留在日志里，旧指针可按 seq 取回。参考实现 `dsh-plugin-magic-context`
  用的就是这条路径。
- `tools/result` / `agent/created` / `session/disposed` 也可用；本 spike 只用
  `session/event`、`agent/pre-step`、`session/disposed` 和 `tools.register`。
- `ctx.tokenMeter.contextPressure(session)` 给出 `pressureTokens` /
  `projectedTokens` / `contextWindow`，可作为 T7 压力带的读数。
- `agent.inject()` 可以在下一步注入一条 UserMessage；本 spike 暂未使用，
  force 回收的占位符直接留在 surface。

## 本 spike 的实现

目录：[`../dsh/t7-context/`](../dsh/t7-context/)

- Host-only Cordis bundle，无 Python 运行时依赖，使用 DSH 原生事件。
- `session/event` 把 `tool/result` 原文写入内存 archive，按日志顺序分配
  `§E<n>§`；插件重启时从 `session.snapshotEvents()` 重建，ID 稳定。
  同时用 `tool/call` 的 `callId → name` 排除 `t7_context` 自身结果，避免
  search/stats 输出再次进 archive 形成反馈环。
- `agent/pre-step` 读取 `ctx.tokenMeter.contextPressure`：
  - 65% / 85% 阈值、保护窗口 `clamp(window × 5%, 8k, 64k)` 与
    “至少最新 8 条”沿用 T7 的默认值；
  - 到 **force** 带才自动把保护窗口外的旧 `tool/result` 替换为
    `[T7 dropped §E<n>§]`；`execute` 带只 land 通过 `t7_context drop` 排队的标签。
- 注册 `t7_context` 工具：
  - `search`：关键词匹配 archive，返回 pointer + snippet + omitted；
  - `expand`：按 `§E<n>§` 返回原文；
  - `stats`：条目数 / 估算 token / 当前压力带；
  - `drop`：把一或多个 tag 排入 execute 带队列；
  - `flush`：手动执行一次受保护的 force 回收，用于受控 live 验证。
- 回调全部 fail-open，单个 T7 错误不会卡住宿主回合。
- 当前安装 `config.reclaim=true`：force 带会自动 drop；该路径先在
  `reclaim=false` 下做了 live 验证，再打开。

## 本 spike 明确没做

- execute 队列由 `t7_context drop` 驱动，不是自动从 L3 渲染省略入队；
- historian / p1–p4 compartment；
- 向量检索；
- 自动把 search hint 注入 UserMessage（`t7_context` 工具按需调用，先用这个）；
- 持久 archive 文件；状态来自 DSH session log + 进程内派生缓存；
- `pending` drop 队列也是进程内状态，插件 reload/重启会丢；尚未落 DSH 存储；
- 不重写 user/assistant 消息，只替换 tool/result surface 节点。

## 验证

- 离线 Node 测试：`cd dsh/t7-context && node --test test/t7.test.mjs`
  （7 passed：阈值/保护窗口、archive search+expand、force drop+工具、
  `t7_context` 结果排除、手动 flush、drop→execute 队列、保护名额排除）；
- 宿主 API 以运行中的 DSH 0.3.0-rc.2 的 `cordis_inspect` 目录为准；
- 已安装到当前 `web` profile：`agent-pap-t7-context` / entry
  `include:agent-pap-t7-context`，`application: applied`；`cordis_inspect`
  的 `Tool.listTools` 已能看到 `t7_context`；
- force surface 替换已通过手动 `flush` 在真实 subagent 会话验证；当前安装已
  打开自动 force（`reclaim=true`）。
- live 只读验证（独立 subagent，使用 `read` 工具读本计划前 5 行）：
  `t7_context search "DSH"` 命中 `§E2§`；`expand §E2§` 返回原文；
  search/expand 后 `stats` 仍为 2 条，证明 `t7_context` 自身结果没有被再次归档。
- 第一次 live 验证曾发现 `t7_context` 的 stats 结果会被自己归档并被下一次
  search 命中；已通过 `tool/call` 的 callId 映射排除，离线测试守护。
- live force 验证：用一个有 9 个 archive 条目的 subagent，临时把
  `protectTokens` 降到 1000 后调用 `t7_context flush`，报告 dropped 6 条；
  随后 `search` 仍 9 命中、`expand §E1§` 仍能取回原文、`stats` 仍 9 条。
  这证明 surface 替换与原文可达在真实 DSH 会话中成立；之后恢复默认保护窗口。
  随后发现 `t7_context` 自身结果会占用保护名额，已改为保护集合只算 archive
  节点，并由离线测试守护；修复后的保护算法没有再次用大样本 live 重跑。
- live drop：在同一个 subagent 上 `t7_context drop tags="§E1§,§E2§"` 回报
  queued 2；随后的 `stats` 显示 `pending 2; pressure 4.1% (defer)`。execute
  带自动 land 还没有在真实 65% 压力下触发，仍由离线测试覆盖。
- 参考 magic-context 0.18.16 仅作为宿主接缝参考，没有直接改它，也没有把它
  装进当前 profile。

## 可选后续（不阻塞 T23 验收）

- [x] Host-only bundle 安装到 `web` profile，`t7_context` 进入 Tool.listTools；
- [x] live 验证只读 archive search/expand；
- [x] 排除 `t7_context` 自身结果，离线测试守护；
- [x] 先做一次受控的 force 回收 live 验证，再打开 `config.reclaim=true`；
- [x] 补 execute 带队列（由 `t7_context` 的 drop 动作驱动；已离线测）；
- [x] live 验证 drop 入队（pending 2）；
- [ ] 在真实会话验证 execute 队列的自动 land（压力过 65% 时）；
- [ ] 决定是否补 historian / p1–p4 compartment / 自动 search hint；
- [ ] 评估 TS/JS 适配继续移植还是桥接 Python T7；不要把 agent-pap 的
  `need: observe/search` 语法硬搬到 DSH 工具调用上。
