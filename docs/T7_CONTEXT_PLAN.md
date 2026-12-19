# T7 · 上下文管理分版计划

> 2026-12-19。T7 的总目标：把上下文管理从「两段式锚点」扩展成**可回溯压缩**。
> 不一次性搬 magic-context；按版本推进，每个版本只增加一个轴，并且都必须保住「原文可达」。
> 参考实现：`@elvisw/dsh-magic-context` **0.18.16**（MIT）。只迁 `core` 逻辑，不迁 DSH 宿主接缝。
>
> **2026-12-19 进展**：v1.7.0 runner 接入已落；v1.7.1 historian
> （`pap/historian.py`，p1–p4 / 一次 repair / fail-closed / §C 原文可达）已落；
> v1.7.2 压力、runner L3 预算带、回收队列/force drop、archive 原子存取与
> cache prefix 记录已落；v1.7.3 关键词检索与 `need: search` 已落（T7 ✅）。
> DSH 对话宿主适配不在本计划内，记 T23。

## 0. 先修参考实现的两个丢点

读 `0.18.16` 时确认了两处「长上下文下丢内容」的具体机制（不是摘要写得不够长）：

1. **压缩后的原文，模型没有可发现的入口**
   - 发布压缩时把整段历史替换为 `[compacted §C<n>§]`
     （参考 repo `src/dsh/management-pass.ts:301`）。
   - `ctx_expand` 的 `message` 明确拒绝 `[compacted §C…§]`
     （`src/dsh/tool-bridge.ts:563`）；`start`/`end` 能读原始日志，但要求模型知道
     DSH 日志 `seq`，而模型通常只看到 `§C<n>§`。
   - 原文在 DSH 事件日志里还在，但**模型看不到、猜不到、拿不到**。
   - **T7 要求**：按 `§C<n>§` / compartment id 就能取回原始 transcript，不要求内部 seq；
     range 读取保留「预算 + 续读」语义，不能把截断当成取回成功。

2. **baseline 预算优先保留旧摘要、静默丢掉新摘要**
   - `renderBaseline` 按 `createdAt` 旧→新遍历，预算用完后后面的跳过
     （`src/core/compartments.ts:401`）。
   - 实测（直接加载 TS 模块）：三个 compartment、预算 28 时，C1(old)/C2(mid) 保留、
     C3(new) 丢弃；与代码注释「older m[0] compartments … drop out」相反。
   - **T7 要求**：选择阶段 importance 高优先、同重要度新的优先，渲染阶段再按时间顺序；
     被省略的段必须
     显式列出 id，且仍可 expand；**禁止静默省略**。

## 1. 边界

**做**：上下文条目的归档/回收/展开、四级观察（L0–L3）、压缩摘要（historian）与
p1–p4 分层、baseline 预算与保护窗口、按需检索。

**不做（本计划内）**：DSH 宿主接缝、设置 UI、Android 桥接、向量模型下载/远程 embedding、
项目记忆的全域/画像体系、跨会话项目记忆（以后单独评估）。

## 2. 数据模型与不变量

候选 API（实现时可改名，语义不变）：

```python
class ContextArchive:
    add(kind, raw, *, origin=None) -> id
    drop(id, reason) -> Placeholder(id, reason)
    expand(id) -> exact raw bytes/str
    compact(ids, *, tiers, importance, covered_range) -> Compartment
    render(budget_tokens) -> RenderResult(text, included, omitted)
    search(query, *, limit, budget) -> SearchResult
```

- `id`：单调递增、会话内唯一、模型可见；`§C<n>§` 等指针必须能直接 expand。
- `raw`：**只追加，不改写**；回收/压缩只改渲染，不删原文。
- `CompartmentTiers`：`p1`（全细节）→ `p4`（最耐久），一次生成（参考插件），
  重要性决定降级速度。
- `RenderResult.omitted`：预算放不下的 id 列表；文本里也必须有省略标记。
- **四条不变量**（每条都要有测试）：
  1. **expand 精确**：`expand(id)` 返回与原文逐字节一致。
  2. **指针可达**：每个压缩/回收占位符都有 id，id 能解析到原文；没有悬空指针。
  3. **预算不悄悄丢**：选新/重要优先、渲染按时间； omissions 显式可查。
  4. **保护窗口优先**：最近窗口内（按 token 算，不按条数）的内容不回收。

`context_schema_version`：数据格式版本与 agent-pap 发布版本独立；默认只前向迁移；
旧档案必须仍能 expand；读到更新的 schema 要 fail-loud，不能猜测解析。

## 2.5 和其他模块互相打通：保留信号

context 只做存储与渲染，不认识状态层；由 `pap/context_policy.py`（L4）把
claims / progress / audit 的**结构化**结果转成 `RetentionSignals`，再注入 archive。
依赖方向仍是 `L4 policy → L2 context`，不反向；runner（L2）不直接 import L4，
由入口层在调用前组装信号。

| 来源 | 信号 | 动作 |
|---|---|---|
| `claims` | STALE / due（答案要重验） | pin 该 claim 及其证据文件 |
| `claims` | BACKED 且被 NOW / DONE 引用 | importance +10，证据文件 +5 |
| `progress` | `CUT` 里的路径片段 | 匹配的条目 importance −10 |
| `audit` | 任一检查非 PASS，或 action != PROCEED | 保护窗口 ×2（压缩更保守） |
| 内容 | 原文完全相同的 live 条目 | 只保留 pin/高重要/最新的一份；原文仍可 expand |

安全边界：**自审查只是压缩力度的信号，不是事实来源，也不是删除权**。
pinned 条目永远不 drop；任何信号都不能改原文；重复项去重后仍可用
旧指针 expand。自审越异常，策略越保守（保护窗口变大），而不是越激进地删。

## 3. 版本切片

> 版本号用 agent-pap 的发布版本；每版只做一个轴，前一版的档案和 API 在后一版仍可用。

| 版本 | 主题 | 交付 | 出口判据 | 解锁 |
|---|---|---|---|---|
| **v1.7.0** | **可回溯底座（第一版）** | `ContextArchive`（原文只追加 + id + expand）；四级观察 L0 tag / L1 摘要 / L2 锚点 / L3 全文；保护窗口（按 token，先配置化）；baseline 预算「新/重要优先、按时间渲染、omitted 显式」；保留信号 `context_policy`（claims/progress/audit）；context schema v1；runner 的观察路径接入（先不启用 LLM 摘要） | 两个丢点各有一条回归测试（压缩后 expand 原文、预算丢旧保新）；指针可达率 100%；无 LLM 调用；不改 system 字节快照；保留信号测试 | **T9 可开工**（存储/展开 API 稳定） |
| **v1.7.1** | **压缩摘要** | historian 调用契约（失败 fail-closed、一次 repair、明确 reason）；p1–p4 摘要与 compartment；`§C<n>§` 可直接 expand 原始 transcript；预算省略标记；参考实现迁移测试（含压缩占位符拒绝的旧行为改为新行为） | 假模型（stub）能生成并校验 p1–p4；真实模型调用单独记录成本/失败；原文仍在、可 expand；不引入静默省略 | **T15（长程编排）可开工**（配合 T9；见 pap-longrun） |
| **v1.7.2** | **压力与自动回收** | token 压力估算；execute/force 两档阈值；保护窗口按 token（参考插件 5% 窗口、clamp 8k–64k 与至少 N 条）；工具输出排队的回收带；cache prefix 稳定性记录 | 压力读数/窗口未知时的行为与参考实现一致；受保护内容不回收；只在允许的 band 改写 surface；写入与崩溃恢复测试 | T15/T19 的长跑验收可用 |
| **v1.7.3** | **按需检索** | archive/compartment 的搜索（先短词/关键词 + FTS，不先上向量）；搜索结果预算与 expand 指针；模型按需取回而不是全量注入 | 搜不到时必须明确「没有命中」；命中可 expand 且原文精确；不把全量历史塞回上下文 | 长期上下文可用性评估 |
| **v1.7.4+** | 未定 | 跨会话项目记忆/向量/画像等——等 v1.7.0–1.7.3 的数据再决定；默认不启动 | — | — |

## v1.7.2 实施清单（已落）

- `pap/pressure.py`：token 压力估算；已知/未知 context window 的降级；
  execute（65%）/force（85%）两档；保护窗口
  `clamp(window × 5%, 8k, 64k)`；至少保留最新 N 条。
- `ContextArchive.protected_ids` 支持 `min_count`（至少 N 条与 token 窗口同时生效）。
- 阈值和窗口默认值集中在 `PressurePolicy`；未知窗口用 assumed window，
  `no-usage` / `no-window` 都先 defer，不凭感觉回收。
- 测试：阈值边界、窗口 clamp、未知窗口、保护窗口 + 计数下限。
- runner 已接：每轮用上一次 `tokens_in` 判带；execute 预算减半、force 预算 0，
  仍由 `select_window` 保护 pinned/保护窗口，omitted 显式。
- `ContextArchive.pending_reclaim`：每次渲染省略的条目进队列；execute 落队列，
  force 再把保护窗口外的 live expanded 条目 drop；序列化保留队列，旧 `§E`/`§C`
  仍能 expand。
- `ContextArchive.save/load`：临时文件 + `os.replace` 原子写，坏文件/未知 schema
  fail-loud；加载后队列、drop 状态与原文都保留。
- runner 记录每次调用的 `context_prefix_hashes / context_prefix_reused`；
  runner 自己不自动落盘 archive，持久化由上层（T15）保存/恢复。

## v1.7.3 实施清单（已落）

- `ContextArchive.search(query, limit, budget_tokens)`：短词/关键词匹配 entry 与
  compartment（tiers/facts/events）；只回 snippet + 指针，不返回全文，不向量。
- 搜索结果按分数排序；预算放不下的候选进 `omitted` 指针，`total` 记录命中数。
- runner 支持 `need: search <关键词>`；结果进 user 的 `search=`，模型再用
  `need: observe §E/§C` 按需 expand。

**版本迭代规则**：

- 每个版本发布前跑全量门禁；带 `context_*` 的测试必须能在没有真模型的情况下跑（假 call）。
- 每个版本只增加一个轴（存储/摘要/压力/检索）；混合改动必须拆版。
- 前一版 `ContextArchive` 产出的数据必须能被新版 expand；不兼容就升
  `context_schema_version` 并写迁移测试，不允许静默读坏。
- 新行为默认保守档（可回溯、原文可达）；需要更高压缩率的开关才升级。
- 版本记录进 `CHANGELOG.md`、README、`docs/TODO.md`；版本号一致性由现有测试守。

## 4. 明确要迁的参考代码（按顺序）

1. `src/core/compartments.ts`：`CompartmentTiers`、`selectTier`、`renderBaseline`
   的预算选择（**修正淘汰顺序**）→ Python 的 `context` 模块 + 测试。
2. `src/core/policy.ts`：execute/force/保护窗口默认值 → `config/params.json` 的参数。
3. `src/dsh/tool-bridge.ts` 的 `ctx_expand` 契约：tag/message/range/verbose 的输入边界；
   新增 compartment 定位器（T7 的改进）。
4. `src/dsh/management-pass.ts` 的发布/基线刷新流程：只迁「替换与引用」语义，
   不迁 DSH seam，接入点等 runner 的上下文生成层。
5. `src/dsh/pre-step.ts` 的压力/回收带决策：v1.7.2 再迁，v1.7.0 不接。

**不迁**：JS/TS 类型系统、DSH surface seam、设置页/遥测、Android 原生桥、
embedding 下载/远程向量、项目记忆的全域与画像体系。

## 5. 测试与度量

- 单元：round-trip expand、指针双向、预算选择（新/旧/重要/omitted）、保护窗口、
  schema 迁移、非法 id/悬空指针。
- 集成：`runner` 观察上下文在预算收紧后仍可 expand 回原文；p1–p4 摘要与原始 transcript
  的对应关系；historian 失败时状态不变（fail-closed）。
- 性质测试/固定票据：不能只在一条例子上通过；旧的 `compartments.spec` 预算测试要
  增加「多段 + 紧预算」的回归。
- 报告口径：context token、expand 成功率（m/n）、指针悬空数、省略数、historian 成本/
  失败率；模型相关重复至少 n≥3，不写单次结论。

## 6. 起手顺序

1. 先做 v1.7.0 的数据模型/不变量与两个丢点的回归测试（不调模型）。
2. 用假 stub 把 p1–p4 接口和 compartment expand 留给 v1.7.1；先把接口定死。
3. 接入 runner 的观察路径，确认 system 字节快照不变，再跑全量门禁。
4. 用 `T9` 的「先问清楚」作为 v1.7.0 的消费者验证（API 可用即可，不依赖真模型）。
