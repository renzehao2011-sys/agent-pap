> **第一次接手先读 [`HANDOFF.md`](./HANDOFF.md)。**

## 回来先看这里

**不要在这里写死数字。** 上一版写了「340 测试、15 道门禁」，
加了两道门禁之后就过期了，而没人会回头改这一段。

状态一律现查：

```bash
bash run.sh                          # 多少道门禁、几红几绿
python3 tools/lint_todo.py --list    # 真正未完成的是哪几项
python3 -m pytest tests -q           # 测试数
```

**当前真实状态**（2026-12-22 核对）：496 测试、19 道门禁全绿、v1.6.1，
未完成 **8 项** —— D13 D14 **D16** **D17** H1 H2 H3 T9。
已迁出 **3 项**：T10 / T15 / T19 → [`pap-longrun`](https://github.com/renzehao2011-sys/pap-longrun/blob/main/docs/TODO.md)。

> **D16 曾被我误标 ✅**：2026-12-07 的「补 ✅」脚本按「整行有没有 ✅」判定，
> 而 D16 那一行描述里写着「2026-12-06 撤回 ✅」，于是被算成已完成。
> 2026-12-18 修：状态只看第一格。

**这 8 项没有一项是「纯代码、不依赖数据、不改架构」的。**
T7 / T20 / T21 / T22 / T23 已完成（2026-12-19），上一批能做的（S3 / T18 / D19 / D23）也都已完成。

**建议协调顺序**（代码先解锁，数据与实验并行攒）：

| 顺序 | 项 | 说明 |
|---|---|---|
| 1 | T15 driver 接线 | T15 初始规划、O1–O3、O5、O6、O4 driver 均已落；下一是把 plan/DAG/门禁/审查/DecisionGate 串成 T15 driver；O4 真实子 agent 与 T20 校准在验收接；T9 剩 D13 值 |
| 2 | T23 可选增强（插空） | pending 持久化、自动 search hint；不阻塞主干 |
| 3 | T15 driver / T19（pap-longrun） | T15 driver 下一；T7/T23 已具备；O4 真实子 agent 与 T20 校准在验收接 |
| 数据 | D13 / D14 / D16 | 真实使用历史、长思考样本、200+ step 交织数据；边跑边攒 |
| 实验 | D17 → H1 / H2 | 真模型调用；等代码稳定后跑，H1/H2 判据在 `HYPOTHESES_GRAIN.md` |
| 复核 | H3 前期负结论复查 | 清单 `EARLY_NEGATIVE_RECHECK.md`；旧结论不直接当定论，需真模型调用与预注册判据 |

> **已确认未跑的八算法（观察名单，不计入当前 8 项）**：
> `MIPROv2 / OPRO / TextGrad / ProTeGi / Shapley / NSGA-II / GRPO / HSIC`。
> 当前 Heavy 只实现 `grid/random/ablation`，`heavy/train` 只有接口，无
> `config/params.json` 产物。前四个被 system 段冻结/前提不成立挡住；
> Shapley/NSGA-II 的工具剪枝只有早期单次负结果（30/30→26/30，且实际把
> observe/verify 也砍了），**尚未在错误集/门禁体系下复核，不能叫已证伪**；
> GRPO 等 GPU + 轨迹库；HSIC 等长上下文数据。详见
> [`TOOL_PRUNING_RECHECK.md`](./TOOL_PRUNING_RECHECK.md)。
> 它们是路线图候选，不是现在可以开工的 8 项之一。

### T7 上下文管理 · 分版

详细计划见 [`T7_CONTEXT_PLAN.md`](./T7_CONTEXT_PLAN.md)（2026-12-19）。
第一版先做「不丢」的底座；每版只加一个轴：

| 版本 | 主题 | 出口 |
|---|---|---|
| **v1.7.0** | 可回溯底座（第一版） | archive/expand、L0–L3 观察、保护窗口、预算新优先 + omitted、保留信号（claims/progress/audit）、两个丢点回归；不调模型 |
| **v1.7.1** | 压缩摘要 | historian + p1–p4 + `§C` 直接 expand；T15 可开工 |
| **v1.7.2** | 压力与自动回收 | execute/force 带、按 token 保护窗口、回收带 |
| **v1.7.3** | 按需检索 | 归档/compartment 的搜索与预算展开；不先上向量 |

T9 已解锁（v1.7.0 已落）；T15 现在只差 T9 的完整实现（T7 v1.7.1 已落，
T9 v2.0 澄清状态机 + v3 planner questioner 模块已落；剩 T15 接线与 D13 值）。
2026-12-19：`pap/context.py`（archive/budget/tiers）、`pap/context_policy.py`
（claims/progress/audit 保留信号）已落并带测试，**runner 观察/预算/tag 展开已接入**；
**v1.7.1 historian（p1–p4、一次 repair、fail-closed、§C 原文可达）已落**；
v1.7.2 压力、runner L3 预算带、回收队列/force drop、archive 原子存取、cache prefix 记录已落；
v1.7.3 关键词检索与 runner `need: search` 已落；T7 完成。

<!-- handoff
step: T7-v1.7.3-search
progress: v1.7.0 runner 接入 + v1.7.1 historian + v1.7.2 压力/回收/存取 + v1.7.3 关键词检索与 `need: search` 全部已落；旧 §E/§C 仍可 expand；T7 完成。
decision: 上下文核心放 L2，跨模块信号适配放 L4；信号通过 pin/boost/protect 注入。
decision: 自审查只调整压缩力度，不掌握事实来源或删除权。
decision: runner 每轮按 context_budget_tokens 选 L3；保护窗口/pinned 保留，其余进 omitted；tag 强制展开不受预算挡。
decision: 同一 target 的 sha 未变时复用 tag；文件变了追加新条目，旧 tag 仍可 expand。
decision: historian 由调用方注入 call(system,user,max_tokens)；p1–p4 一次生成，解析成功后才 compact。
decision: 失败 fail-closed：两次都无合法 JSON 就不改 archive；transport error 不重试，invalid output 只 repair 一次。
decision: runner 可接收外部 ContextArchive；§C 与 §E 一样用 need: observe <tag> 取回（§C 返回原始 transcript）。
decision: 压力读数用 token/window 判 defer/execute/force；窗口未知用 assumed_window，保护窗口 clamp(window×5%, 8k, 64k)。
decision: protected_ids 支持至少保护最新 N 条；计数下限与 token 窗口同时生效。
decision: runner 用上次 call 的 tokens_in 判带；execute 将 L3 渲染预算减半并落 pending 队列，force 再把保护窗口外 live expanded 条目 drop。
decision: pending_reclaim 随 ContextArchive 序列化；被 drop 的条目只改状态，§E 仍可精确 expand。
decision: 渲染省略的条目进入 pending_reclaim，下一轮 execute/force 才 land；defer 只排队不 drop。
decision: ContextArchive 用 to_dict/from_dict + 临时文件 replace 做原子存取；坏文件/未知 schema fail-loud。
decision: Result 记录每次模型调用的 prefix hash 与是否复用；runner 自己不自动写 archive。
decision: 检索先用短词/关键词匹配 entry 与 compartment，不向量；返回 snippet + 指针，预算放不下进 omitted。
decision: runner 的 `need: search <query>` 结果进 user 的 `search=`，模型再用 observe 指针按需 expand。
why: 低层不能 import 高层；原文可达和保守回收优先于压缩率。
why: 摘要只在契约验证成功后替换渲染，失败时不留下半成品 compartment。
why: 压力只决定何时允许回收；原文仍可 expand，保护窗口内不回收。
why: 模型不需要全量历史；按需检索能把上下文留给当前决策。
pitfall: 参考实现 baseline 按旧到新遍历，预算不够时会静默丢弃新摘要。
pitfall: 压缩占位符依赖内部 seq 才能 expand，模型只看得到 §C 指针。
pitfall: tag 索取若仍受预算约束会“请求了却看不到”，所以强制展开优先于 budget。
pitfall: 压缩占位符必须走 §C 原文 transcript，不能要求模型知道内部日志 seq；§C expand 不依赖 seq。
pitfall: 没有 usage 时必须 defer；窗口未知不能假装有精确保护窗口，只能先假定窗口判级、保护窗口退回计数下限。
pitfall: 搜索只回 snippet 时必须保留指针和 total；没有命中要明确 total=0，不能假装搜不到就是没有。
constraint: context 禁止 import claims/audit；所有信号必须在入口层计算后传入。
constraint: pinned 永不 drop；drop/compact 只改状态，expand 永远返回原文。
constraint: runner 只 import context（L2）；context_policy（L4）由 step_run/run_task 组装后经 retention 传入。
constraint: historian 只通过注入 call 调用模型；门禁测试用 stub，不调真模型。
constraint: archive 能原子存取，但 runner 不自动落盘；T15 若需崩溃恢复，负责保存/加载 archive。
constraint: 检索只做关键词匹配，不引入向量/embedding；DSH 对话宿主适配是独立的 T23。
-->

### T22 会话交接 · v1

格式与工具见 [`SESSION_HANDOFF_PLAN.md`](./SESSION_HANDOFF_PLAN.md)。
工作区收尾规则在 `/root/workspace/AGENTS.md`。

<!-- handoff
step: T22-session-handoff-v1
progress: v1 已落盘：TODO handoff 注释规范、tools/handoff_summary.py、工作区 AGENTS 收尾规则、技能模板；v2 宿主级钩子未做。
decision: 交接信息先写进 TODO 大步骤边界的 HTML 注释；摘要由固定字段渲染，不调用模型。
why: 新对话缺的是决策和约束，不是旧对话全文；让仓库承载可验证的结论。
pitfall: 旧技能名 dsh_context_handoff 含下划线，DSH 只认 kebab-case，导致技能根本没被加载；已改为 dsh-context-handoff。
pitfall: 注释里写“见上文”会让新对话仍然缺上下文；行内代码示例也会被误识别，所以解析只认行首注释。
constraint: 五个字段必填，缺字段 fail-loud；摘要只写结论和依据，不塞 think 或原始工具输出。
constraint: 第一版由工作区 AGENTS 指令和技能驱动，不是宿主 hook；不要声称会话结束被强制触发。
-->

### T9 引导提问 · v2.0

分版见 [`T9_ASK_PLAN.md`](./T9_ASK_PLAN.md)。

<!-- handoff
step: T9-v3-questioner
progress: v1 answer 锚点 + v2.0 clarify 状态机 + v3 questioner 模块已落（`pap/questioner.py`、5 条测试；总问题数无全局上限，支持 plan/gaps 多轮）；剩 T15 接线与 D13 值。
decision: answer 证据哈希只取 REQUIREMENTS.md 的 A<n> 段，不取整份文件。
decision: clarify 不改 runner 的执行循环；有 ambiguity 时 runner 不启动，clarify 通过注入 answerer 收答案，清空 ambiguity 并写 requirements 后才放行。
decision: 已 BACKED 的 answer claim 直接复用，不再问；STALE 才重新问。
decision: 无回答器且 allow_assume=True 时用默认值继续，同时写 ASK_QUEUE.md。
decision: questioner 只生成候选问题、不写 REQUIREMENTS、不分配最终 ID；`clarify.parse_questions` 校验，ID 留给 clarify 按现有编号分配。
decision: 问题数量不设全局上限；每轮可按回答器/界面设 `max_questions`，总轮数由下一个验收节点的信息完备性决定。
decision: questioner 接受 `plan` 与 `gaps`，T15 planner 生成待做/里程碑后只对缺口发起下一轮。
decision: questioner 默认用 compiler 档模型；测试注入 call，不联网；非法 JSON/契约错误抛 QuestionerOutputError。
why: 改 A4 不能把 A3 的答案降级，否则同一问题会被反复问；D13 的数值虽未标定，锚点机制可以先修。
why: 问题属于进入 runner 前的输入约束，不该混进 observe/act/verify 循环。
why: 让 planner 先问再执行，但问题生成与状态机分开，避免模型输出直接改需求或重复分配 A 编号。
why: 长程的验收节点间距会越来越大，一次性问题额度无法覆盖到下一个节点；需要规划后 gap check 再问。
pitfall: 整文件 hash 会让所有 answer 共享同一个证据，改一处全部 stale；裸 answer（无 files）会 UNBACKED 并触发 audit C4。
pitfall: 段落边界取到下一个同级/更高级标题，嵌套标题归父段；编号行必须能被 A<n> 识别。
pitfall: questioner 若直接给 A1 可能与已有 REQUIREMENTS 的 A1 冲突；模型输出不预分配 ID，由 clarify 统一落号。
pitfall: questioner 可能过度提问或问仓库已能决定的事；prompt 明确限制，输出仍经契约校验；不合法就 fail-loud。
constraint: D13 的 claims.ttl_steps 值仍待真实使用数据；T9 仍是 ◐，不要声称 T15 已解锁。
constraint: 无 ambiguity 时行为必须与现在完全一致；问题数无全局上限，每轮最多由调用方按需设限，且必须有自由文本选项。
constraint: clarify 的答案写回 REQUIREMENTS.md 后才建 claim；缺 need 时 runner 用 E_NEED_MISSING 拦截。
constraint: questioner 尚未接进 run_task/T15；T15 必须做 plan→gap check→再问循环，缺信息不能直接执行；D13 值仍待真实数据。
-->

### T23 · DSH 对话上下文宿主适配（profile-wide 已可用）

计划见 [`T23_DSH_ADAPTER_PLAN.md`](./T23_DSH_ADAPTER_PLAN.md)。

<!-- handoff
step: T23-dsh-host-spike
progress: Host-only bundle 已安装并验证每个新对话可用 `t7_context`；live 验 stats/search/expand、force、drop 入队；修复自归档反馈环与 t7 自身结果占保护名额；Node 离线测试 7 条通过；按用户验收（只需每个对话可用、不做 sidecar）T23 已 ✅；historian/自动 hint 等列为可选后续。
decision: DSH 宿主用 Cordis event/waterfall + session.append surfaceOp，不直接改第三方 magic-context。
decision: archive 的 E 编号从 session log 派生（跳过 T7 占位符），插件重启可重建。
decision: 本 spike 的 execute 队列由模型显式 `t7_context drop` 驱动；historian/自动 hint 暂不做。
decision: 用 `tool/call` 的 callId→name 排除 `t7_context` 自身 tool/result，避免搜索反馈环。
decision: force 回收先用 protectTokens override 做受控 live 验证，验证后再打开 reclaim=true；保护集合只算 archive 节点，不算 t7_context 自身结果。
why: T7 核心已在 agent-pap runner 完成，T23 只解决宿主接缝；先证明能挂上，再决定正式插件/移植范围。
pitfall: DSH 的 `agent/pre-step` 是 admitted user batch，不是完整历史；历史回收应走 session.surface + session.append，不要错误改写 messages。
pitfall: `session/event` 的 `tool/result` 形状和 state 必须 fail-open；插件错误不能卡宿主回合。
pitfall: `t7_context` 自身 stats/search 结果也会进入 `tool/result`；不排除就会在下一次搜索里命中自己。
pitfall: force 保护窗口是 token 窗口加最新 8 条；只造少量小结果验证不出 drop，必须让 archive 超过保护预算。
constraint: 当前安装 reclaim=true，自动 force drop 已开；execute 队列需 drop 动作触发，historian/自动 hint 未做，不能声称完整 T7 已自动作用于 DSH 对话。
constraint: DSH 适配的 pending drop 队列还是进程内状态；插件 reload/重启会丢，未落 DSH 存储。
constraint: 不直接改 `dsh-plugin-magic-context` 参考仓库；它同时标注的 engines 不含当前 0.3.0-rc.2，不能假定可直接安装。
constraint: 用户验收只要 profile 级每个对话可用；不引入 Python sidecar，agent-pap 完成后只做语义对齐。
-->

---

## 两条线归属（2026-12-06 重排）

MVP 跑通后，D/T 的优先级变了：**参数标定的业务价值已验证，不再是瓶颈；
质量保障类反而更重要**——防止已经能干活的东西悄悄坏掉。

按「要不要重算力」分三类：

### L 类 · Light 线，现在做（手机可跑、成本低、不依赖大评测集）

| 项 | 做什么 | 为什么现在做 |
|---|---|---|
| **T20 ✅** | ~~Q-FP 审查质量门禁~~ **已完成**（2026-12-19）：`docs/QFP.md` + `tools/qfp.py`（第 18 道门禁）；19 例（clean 2 / partial 7 / multi 4 / false_symptom 4 / cheat 2，holdout 5）；假阳性 0/6、检出 13/13、定位精确/召回 17/17、正确部分保留 116/116；`evaluate(judge, repeats>=3)` 供模型审查报 m/n | 补上「审查器本身可信」。第一版接 `audit`；子 agent 的 plan/diff 语料归 `pap-longrun` O4，复用同一指标口径 |
| **T21 ✅** | ~~金标设计规范 + lint~~ **已完成**（2026-12-19）：`docs/GOLDEN_NORM.md` + `tools/lint_golden.py`（第 17 道门禁）；新金标强制 `reference` 并实际跑 pytest，旧 26 条列 `golden/legacy_no_reference.txt` 豁免；测试防篡改守卫 `golden/guard.py` 已接入两个 golden runner | 现在可做；`pap-longrun` 的长程验收复用同一规范 |
| **T22 ✅** | ~~会话交接 v1~~ **已完成**（2026-12-19）：`docs/SESSION_HANDOFF_PLAN.md`；`tools/handoff_summary.py` 把 TODO 的 `<!-- handoff ... -->` 注释生成迁移摘要（进度 / 决策和原因 / 为什么这么解 / 踩坑 / 下一步隐含约束）；工作区 AGENTS + 技能模板补会话结束规则 | 新对话不丢“为什么这么定”。v2 的宿主级自动钩子单列，不阻塞 v1 |
| **D19 ✅** | 记账门禁：记了账的 run 必须带 `tokens_out > 0` | ERR-023 的补丁，纯代码 + 测试 |
| **D21 ✅** | 门禁副作用门禁：跑完 `run.sh` 后 `app.db` 的 step 不许回退 | ERR-024 的补丁，纯代码 + 测试 |
| **T14** ✅ | ~~独立审查（读 diff / 测试 / hash），零模型调用~~ **已完成**（2026-12-06） | `pap/inspect.py` 六项检查，已接入 `run_task` | E1 说了没做 / E2 编造结果 / E3 证据失效 / E4 越界 / E5 拿旧结果充新 / E6 STALE 当有效。11 条测试全是「构造欺骗必须抓到」，反向验证过 |
| **T16** ✅ | ~~错误 → 门禁转化~~ **改成归并形状**（2026-12-06） | 全写会让门禁繁杂，没人看等于没有 |
| **E-R** ✅ | 错误→测试注册表（2026-12-10） | S0/S1 错误显式登记到 `tests/err_registry.py`（2026-12-19 起 11 条，含 ERR-030/031），`test_err_registry` 查文件与函数都真实存在；`tools/errlook.py` 查「谁守着它」。**不转成门禁** —— T16 已定「全写会繁杂，没人看等于没有」 |
| **T17** ✅ | ~~每批收尾扫错误集~~ **首轮已完成**（2026-12-07） | 80 条未勾 → 65 条。带「自动化」提示的 16 条挨个验证，15 条早已实现（只是没勾），唯一没做的 ERR-018 `section_sweep --selfcheck` 已补并反向验证。工具：`tools/scan_error_prevention.py`。剩 65 条是纯人工约定（写通过率先问 n、归因前先做对照等），没法自动化，靠 review 时对照 |
| **D2** ✅ | ~~v1.5.0 后 9 个提交未发版~~ **已发 v1.6.0**（2026-12-07） | 实际差 53 个提交，不是 9 个（描述早过时）。已打 tag 并推送 |
| **D6** ✅ | ~~缺 V1.3–V1.5 checklist~~ **已补** | `docs/V1.3-1.5_CHECKLIST.md`，按 V1.0–1.2 的老格式（现状证据 → 改了什么 → 验收指标） |
| **D10** ✅ | ~~PLAN_LONGTERM 与版本路线不同步~~ **已归档** | 文件已移入 `docs/archive/`，头部标注 `ARCHIVED-BY-PAP`，版本号语义作废、指向 TODO |
| **D7** ✅ | ~~g21 的 3/6 是副产品，需说清~~ **D24 已答** | 不是「副产品」也不是「难」：双峰。PASS 全 3 轮（只改目标行），FAIL 全 8–16 轮（重写整个函数）。见 `PARAM_SENSITIVITY.md` D24 |
| **S2 ✅** | `config/params.json` 接入各模块 | 让 Heavy 线产物真生效 |
| **T11 ✅** | 动态调参页面（本地 UI，零模型调用） | 配合 S2 |

### X 类 · Light 线可跑，但需大量评估（几小时 / 几十元）

**特征**：不需要 GPU，手机能跑，但一次结论要几十到几百次真模型调用。
排队做，不做不算欠账。

| 项 | 需要什么 | 成本 |
|---|---|---|
| **D20 ✅** | observe 上限 2 够不够 | 改常量 + 跑 ~30 次 |
| **D23 ✅** | near-miss 金标 3–5 条 | 每条要造 base+test，再跑几次验证 |
| **D17 ◐** | T8b 重测：`guard_budget` 已做（60 次）；`MAX_BAD_RETRY` 仍缺 | `MAX_BAD_RETRY` 需 ≥5 条 × n≥6，约 60 次 |
| **D14** | `reasoning_growth.WATCH/INFLATE` 标定 | 需要长思考样本，现有数据不足 |
| **T8** ✅ | ~~`roi_anxiety: 0.5` 标定~~ **问题不在值，在指标语义**（结论已出，工作转 T18） | 不是缺数据，是缺语义 | ROI 低有两种相反原因：① 代码在改但测试没抓到（真问题，该审查测试）② 代码根本没改（正常）。单一阈值分不开，**标定它会得到精确的错误**。修法：加第二个条件「代码在变」才冻结 → 记为 T18。0.5 暂留（低风险：实测 ROI 多在 0.9+，ANXIETY 只是禁测 3 步） |
| **T18** ✅ | ~~重设计 C6 的测试 ROI 判据~~ **已完成**（2026-12-09） | `tests` 表加 `code_hash`，`ledger.code_changing()` 三态（True/False/None），C6 低 ROI 时按三态分流。**无需等 T15** —— 跑实验时 ROI=0 的误报已经在发生 |

### X·新 · 预备假设（`docs/HYPOTHESES_GRAIN.md`，跑前已定判据）

这两条写于 2026-12-06「跑前」，判据都定死了、**禁止事后改**，但一直没跑。
它们不是待办事项，是**待验证的假设** —— 跑完可能成立也可能不成立。

| 项 | 做什么 | 判据（写死在 HYPOTHESES_GRAIN） |
|---|---|---|
| **H1** | 任务粒度改造能否治「字段漂移」：把「给完整文件重写」换成「给签名 + docstring + 键名，只补函数体」 | T2 类字段漂移计数**降为 0**，且不得新增「改动骨架签名 / docstring 键名」的失败 |
| **H2** | 任务粒度是否触及「不出码」—— **不许假设同源** | 必须报成三态之一：**被治好 / 无变化 / 变差**。不许合并进总 PASS 数 |
| **H3** | 前期判负结论逐条复查（输出信封/NOTE、工具剪枝、ACCEPT、v4-pro 可测性、system/TOOLS 段、温度控制、缓存 0.93 未复现）；清单见 [`EARLY_NEGATIVE_RECHECK.md`](./EARLY_NEGATIVE_RECHECK.md) | 每条在当前错误集/门禁下预注册复跑；旧 JSON 不能直接当结论 |

**护栏（跑之前不许改）**：
1. 每格 **5 次重复**（现有所有 PASS 都是 1 次样本，噪声级）
2. 故障注入：「键名对但逻辑错」的实现，确认 gate 能拦
3. Census 三类分开计数：**字段漂移 / 不出码 / 其它**，禁止只给总 PASS
4. 两域都跑：coupon（6 任务）+ 数值工具（3 任务）
5. 若 H1 成立而 H2 无变化 → 结论只能写「任务粒度治约束遵从，不治不出码」
6. **红线：不许再动 system**，`v_lean` 锁定

**成本估计**：H1 是 2 域 × 5 次 = 10 次；H2 是三条不出码各归因，约 15 次。
合计 ~25 次真模型调用，1-2 小时。

<!-- handoff
step: H3-early-negative-recheck
progress: 已盘点 7 条前期负结论（R1–R7），有原始 JSON 的已标出；H3 尚未开始复跑。
decision: 旧结论只作早期证据，不叫“已证伪”；逐条在当前错误集/门禁下预注册后复跑。
decision: R2 工具剪枝因实际把 observe/verify 一起砍掉，先重做实验设计；详见 TOOL_PRUNING_RECHECK.md。
why: 这些结论形成于错误集/门禁体系之前，样本和条件不足以当定论；用户要求逐条复查。
pitfall: 不能只拿旧 JSON 宣布“仍成立”；不能把 H3 和八算法路线图混成“现在全要跑”。
pitfall: R1/R3/R4/R5 也各有样本量、格式、模型和任务混杂，必须按域分开报告。
constraint: H3 需要真模型调用和参考仓库；先列清单/预注册，不立即开跑。
constraint: 复查前不改 v_lean、预算等已冻结默认值；如结果推翻旧结论，另开变更评审。
-->

<!-- handoff
step: early-optimization-audit-2026-12-22
progress: 早期输出/prompt-v_lean/工具剪枝与 R1–R7 复核落盘 docs/EARLY_OPTIMIZATION_AUDIT.md；修 envelope 的三处缺口（报告四键 parse 回填、emit/check 四段齐全、分区顺序）并加 3 条测试；README/README.en/多份旧文档去掉 686B 3/3、结构合规 3/3、多轮 drift 0、工具剪枝单调变差等无证据口径；R3/R4 等 7 个实验输出路径统一到 experiments/results，cache_probe 补落盘；v_lean runner 预注册对照已跑，HINT 补 META 模板后重跑（结果在 experiments/results/v_lean_runner_review.json）；R1b/R2-ext 补测；测试 496 passed。
decision: v_lean 暂不改默认、槽正文不改字节；其“705B，3/3”旧数字留待单独评审。
decision: 以原始 JSON 为准，没有归档脚本/数据的早期结论一律降级为“自述/无证据”。
why: R5 的 fix_probe V2/V3 逐字节相同，686B 槽不在该批条件；当前 runner 对照显示 HINT 是强混杂因素。
why: envelope 报告字段原先只写不收、四段齐全和区顺序也没校验，属于输出优化实现的真实缺口。
pitfall: 真实 runner 只用 E.parse 不用 E.check，HINT 要求代码块放 NOTE 后会绕过 NOTE 120 字限制；协议未改。
pitfall: R1/R3/R4/R6/R7 未重跑；不要用 n=3 简单任务宣称 v_lean 或 v_simple 谁更好。
constraint: 不改 accepted 夹具；不改 v_lean/system 字节；不改 T15 R2 已完成修复；真实模型实验先预注册并报告 n/预算/HINT 条件。
-->

<!-- handoff
step: r-series-rerun-2026-12-22
progress: 第二轮：v_lean 槽正文等字节去旧数字（仍 686B，快照重建）；NOTE 后代码围栏解析为信封外、HINT 写 NOTE≤120、runner 接 E.check（+2 测试）；R1/R3/R4/R6/R7 预注册真跑，结果在 experiments/results/*_recheck.json 与 docs/R_SERIES_RECHECK.md；测试 496 passed、lint_counts/lint_numbers 通过；error-dataset 54 条。
decision: 保持 v_lean 686B 与默认槽不变；删旧测量文字只做等字节替换。
decision: 旧 R1/R3/R4 结论在当前 endpoint 未复现，未据此改默认；结论按 n 使用。
why: 旧数字受单轮/小样本/旧 endpoint 影响，且 user HINT 是强混杂。
pitfall: R1 多轮 drift 未测；R2 核心外选择未测；R4/R6/R7 样本小。
constraint: 不改 accepted 夹具；不改 v_lean 字节数；真实实验先预注册并报告 n/预算/HINT。
-->

<!-- handoff
step: r-series-round3-2026-12-22
progress: R1b 多轮 drift（ladder_l2/l3 各 5 次，31 calls，parse/check 31/31、intent drift 0/31、PASS 10/10）；R2-ext（带 sql_query/notify/git_commit 触发词的 3 任务，selected≠core，full/core/selected=14/15、15/15、13/15）；发现并修 v_lean+HINT 缺 META 七行模板（ERR-055），HINT 嵌入 literal_template 后重跑 v_lean 对照（15/15、15/15、5/15、0/15）；测试 496 passed。
decision: HINT 模板放 user，不改 system 字节；v_lean 仍默认。
decision: R2-ext 仍是文本工具表范式；R1b drift 0 只覆盖这 31 次调用。
why: 旧 parse-only 放行错误 META 字段，接入 E.check 后暴露 HINT 缺模板；必须用 E.ENV_SPEC.literal_template 并把测试锁住。
pitfall: precheck 结果异常，不作结论；T15 R2 尚未恢复；R 系列 n 小。
constraint: 不改 accepted 夹具；不改 v_lean 字节数；真实实验先预注册并报告 n/HINT。
-->

---

### H 类 · 需要重算力或架构大改（按 ROADMAP_FULL 走）

| 项 | 卡在哪 |
|---|---|
| **D13** 值 | claims 数据攒不起来（`run_once` 删库 + subs 去重走 direct），需真实使用历史 |
| **D16** 值 | 需 200+ step 交织数据，约 2 小时 × 多轮 |
| **T7 ✅** | ~~v1.7 上下文管理（可回溯压缩）~~ **已完成**（2026-12-19）：v1.7.0 接入 → v1.7.1 historian → v1.7.2 压力/回收/存取 → v1.7.3 关键词检索；DSH 宿主适配另立 T23；见 [`T7_CONTEXT_PLAN.md`](./T7_CONTEXT_PLAN.md) |
| **T9 ◐** | v2.0 引导提问：v1 answer 锚点 + v2.0 clarify + v3 planner questioner 模块已落（支持 plan/gaps 多轮）；T15 初始规划接线已落，剩 T15 driver/执行前置 + D13 值；见 [`T9_ASK_PLAN.md`](./T9_ASK_PLAN.md) |
| **T23 ✅** | ~~DSH 对话上下文宿主适配~~ **已完成（用户验收：每个对话可用）**：profile-wide 插件已装，`t7_context` 与自动 force 可用；historian/自动 hint 等为可选后续 |
| **P0–P8** | 见 `ROADMAP_FULL.md`，含 GPU 训练层 |

> T15 / T19 / T10 已迁往 [`pap-longrun`](https://github.com/renzehao2011-sys/pap-longrun/blob/main/docs/TODO.md)（2026-12-19）。本仓不再有这三项待办。

---

### 顺序建议

```
第 1 步  L 类里的「门禁三条」：D19 ✅ / D21 ✅ / T16 ✅（T16 改为形状归并）
         —— 都是把已知错误固化成装置，成本最低、防的是「悄悄坏掉」
第 2 步  T14 独立审查 + T8 阈值
         —— 审查是后续一切优化的判别器，且必须零模型调用
第 3 步  S2 + T11
         —— 让参数层真的可调，完成分线的闭环
第 4 步  X 类按性价比排队（D20 ✅ → D23 ✅ → D17，D17 只剩 MAX_BAD_RETRY）
第 5 步  H 类按 ROADMAP_FULL 的 P0–P8 走
```

**一句话**：原先的 D/T 一条没废，只是从「按编号顺序做」改成「按新目标重排」——
MVP 之前参数标定是瓶颈，MVP 之后质量保障是瓶颈。

---

## 一、已完成（已验证）

| # | 任务 | 证据 |
|---|---|---|
| **T1 ✅** | 缓存从「优化」改名为「约束」 | `README.md` 191 行 |
| **T2 ✅** | 死代码处理：`reasoning_growth` / `select_tools` | `docs/DELETION_AUDIT.md` |
| **T3 ✅** | `limit=3` 去留 | 同上 |
| **T4 ✅** | 大文件金标（1 条，g21 179 行） | `golden/cases/g21_bigfile_tax.json` |
| **T5 ✅** | `MAX_DETAIL_BYTES` 大文件验证 | `d946454` |
| **T6 ✅** | 剩余参数扫描 | `docs/PARAM_SENSITIVITY.md` |
| **T8 ✅** | 自审查阈值（`0.97` 已删，`0.5` 标定完） | `7fd1ce1` |
| **T8b ✅** | `MAX_BAD_RETRY` / `guard_budget` 测不出 | 已被 D17 部分推翻：`guard_budget` 5 条 × n=6 重测后维持 base=6；`MAX_BAD_RETRY` 仍待测（见 D17 ◐） |

门禁与测试数现查（见文件开头），不在历史记录里写死。

---

## 二、欠账（按来源口径逐条核出）

### A. 记录与版本类

| # | 欠账 | 证据 | 出于 |
|---|---|---|---|
| **D1** ✅ | ~~CHANGELOG 缺 `v1.5.0` 段~~ 已补 | 含 ANCHOR_MIN_LINES 拐点表 | CHANGELOG |
| **D2 ✅** | `v1.5.0` 后 9 个提交未发版 | `git rev-list --count v1.5.0..HEAD` = 9 | git |
| **D3** ✅ | ~~版号冲突~~ 已校正 | Unreleased 改为「将发 v1.5.1」并写明 v1.7 留给上下文管理 | CHANGELOG |
| **D7** ✅ | ~~g21 的 3/6 只是副产品~~ **D24 已答** | 见 PARAM_SENSITIVITY 的 D24 节 |

### B. 结论可达性

| # | 欠账 | 证据 | 出于 |
|---|---|---|---|
| **D4** ✅ | ~~`PARAM_SENSITIVITY.md` 是孤岛~~ 已加「参数默认值怎么定的」小节（中英双版） | README + README.en |

### C. 样本与方法类

| # | 欠账 | 证据 | 出于 |
|---|---|---|---|
| **D5** ✅ | ~~大文件金标只有 1 条~~ 已补到 3 条（g21/g22/g23） | 192–203 行，两个新域 |
| **D9** ✅ | ~~槽位不是参数化生成~~ **机制已完成** | `build_system(sections=, overrides=)`；默认字节不变（686/2100/1943/3761/2134/1996）；实测待做 | 见 `PARAM_SENSITIVITY.md` D9 段 |
| **D11** ✅ | ~~g04 的 p=0.2 成因未查清~~ 已查：**现 3/3 PASS**（2026-12-06） | 都是 2 轮：1 observe + 1 mutate。历史 p=0.2 是 v1.2 原因不回填时代的遗留，已被修复 | PLAN.md |

### D. 文档缺档

| # | 欠账 | 证据 | 出于 |
|---|---|---|---|
| **D6** ✅ | ~~缺 V1.3–V1.5 checklist~~ **已补** | `docs/V1.3-1.5_CHECKLIST.md` |

### E. 版本语义分裂

| # | 欠账 | 证据 | 出于 |
|---|---|---|---|
| **D10** ✅ | ~~**PLAN_LONGTERM 的版本路线与实际完全不同**~~ **已归档** | 移入 `docs/archive/`，头部标 `ARCHIVED-BY-PAP`，版本号语义作废 |

| 版本 | PLAN_LONGTERM 说 | 实际做了 |
|---|---|---|
| v1.1 | 上下文记忆管理 | `observe` 上限 2 + `unsupported` 细分 + `set_docstring` |
| v1.2 | 半自动对话迁移工作流 | 20 条金标五步记录 + `pipeline --model` 委派 |
| v1.3 | 参数敏感性扫描（0.1 步长） | 链路审计（`chain_audit`） |
| v1.4 | 精细扫描（0.02 步长） | 分档机制（`profile.py`） |
| v1.5 | 可视化调参界面 | 参数敏感性扫描 |

**四行全对不上。** 长期计划写于 11-30，之后走的是另一条路，但文件没更新过。

后果：任何「按 v1.3 的计划」这类说法都是歧义的。

### F. 待办源分散（本次要解决的）

| # | 欠账 | 证据 |
|---|---|---|
| **D8** ✅ | ~~3 个活源互相冲突 + 2 个外部文件过期~~ 已合并为单一真相源 | 本文件即产物 |

### G. 已作废

| # | 原记录 | 为什么作废 |
|---|---|---|
| **D12** ✅ | ~~V1.1「未做：5 次采样」~~ 已在原处标注作废 | T8b 已证 n=5 也不够 |

### H. 表外参数标定（2026-12-06 扫代码补出，编号 D13–D16）

这几个参数**从来没进过任何表**——`PARAM_SENSITIVITY.md` 只收了「文档里提过的」，
没被提过的就永远进不来。扫 `pap/` 全部模块常量与函数默认值才翻出来。

| **D13** ◐ | `claims.ttl_steps` 标定（现值 8，估的）<br>T9 的 `answer` 锚点/clarify 证据链已修；**剩 TTL 值仍阻塞 T9 完整验收** | 机制✓，**值只能等真实使用** | ✓ 机制：ttl=4/8/16 时恰好第 4/8/16 步被抓，不早不晚。✗ 值：`run_once` 每次删库（已加 `PAP_KEEP_DB`），且 subs 去重让第二次跑走 direct 提前返回 → claims 攒不起来。demo 循环造数据等于自己设年龄，不算标定 |
| **D14** | `reasoning_growth.WATCH=1.8 / INFLATE=2.5` 标定 | 需要真模型的 thinking 样本 | 该测：推理膨胀的两道线，从没标定 |
| **D15** ✅ | ~~`step_run.BUDGET=5000` 撞限率~~ **实测 14.6% → 改 8000**（2026-12-06） | 48 轮金标实测：p50 717–828，p95 和 max 顶到 5000。**撞限的 3 个任务全 FAIL，全是 `E_UNPARSABLE`（输出被截断）**。改 8000 后撞限 0/48、max 5694 | 已落地 |
| **D16** ◐ | `ledger.test_roi(window=10)` 窗口标定 | 机制✓，**标定未达稳定样本量**（2026-12-06 撤回 ✅，待用户定是否投 200+ step） | 四次采样 w40 分别 19%/6%/16%/6%，**在 6–19% 之间乱跳**。原因：① 分段执行让波动集中在序列两端（已加 `--interleave`）② 样本量不足，区分 15% 与判据 20% 需 200+ step，现有最多 48。唯一稳定观察：**四次均未超 20%**，故窗口不过分敏感；但 w=10 是否最优无从判断 |
| **T16** ✅ | ~~错误 → 门禁转化~~ **已完成：22 条归 7 类形状**（2026-12-06） | 用户判断：逐条加门禁会让门禁繁杂 | 见 `docs/ERROR_SHAPES.md`（2026-12-06 快照，未含后来的 ERR-023~029）。**结论：不为每条错误单独加门禁**（当时 13 道；后来 D19/D21/S3/并发又补 4 道，现以 run.sh 为准）。能自动抓的 A（假数据）/C（副作用）/D（样本不足）/E（声明不符）已有防线；B（假检查）/F（静默降级）靠门禁 + 流程约束；G（归因错误）只有人判据。新增门禁的门槛：这个形状是否比现有 7 类更基础 |
| **T17 ✅** | **每批收尾扫错误集**：看有没有新的错误形状出现 | 流程，不是代码 | 判据改成：**是否出现第 8 类形状**。同一形状的重复错误不新增门禁，只补案例 |
| **D18** ✅ | ~~`c4_retention` 重跑~~ **参数不存在，已关闭**（2026-12-06） | 官方文档只列 `prompt_cache_hit_tokens` / `prompt_cache_miss_tokens`，无 retention 参数；且写明缓存「几个小时到几天」才清空。实测：带 `24h`、带瞎写值、带不存在字段**全部 HTTP 200**，未知字段被静默忽略 → verdict=`no_such_param`。加 `precheck()` 后不再白等 |
| **D19** ✅ | ~~记账门禁~~ **已完成并加强**（2026-12-06 / 2026-12-07 补运行时检查） | 两道：静态 `check_ledger_honesty.py` + 运行时 `check_ledger_tokens.py` | 静态那道查代码形状（token 只能来自 `Result.tokens_out`），**抓不到「代码对了但数据是 0」**——ERR-023 前半段正是这样。所以补了运行时那道：查 `runs` 表，调过模型的 kind（golden/exec 及将来新增的）令牌必须 >0；audit/demo/compile/handoff 不调模型，0 是诚实的。反向验证 7 条 |
| **MVP** ✅ | **手机上跑通真实任务闭环**：`pap/run_task.py` + 3 次实测（2 PASS + 1 正确报错） | 用户要求：先验逻辑成立，GPU 的最后做 | 见 `docs/MVP.md`。零 GPU、零 Heavy 依赖。踩了两个坑：路径覆盖丢 compiler 精确提取、写了假测试（复刻逻辑，改坏代码照样绿） |
| **S3** ✅ | ~~实验日志 `log.tsv`~~ **已完成**（2026-12-09） | `tools/exp_log.py` 九字段追加写；9 个写 `out/` 的实验全部接线；门禁 `check_exp_log.py`（含接线检查）。核心设计：`seed=none` 与 `seed=0` 必须分得开 —— 分不清就是 ERR-023 的形状 |
| **S1** ✅ | **两条线边界**：`docs/TWO_LINES.md` + `heavy/` 骨架 + `pap/config.py` + `tests/test_line_boundary.py`（7 条，反向验证过） | 用户要求分线：Light 线零 GPU，Heavy 线离线产出配置与模型 | `pap/` 不许 import `heavy`，由测试强制；没有 `config/params.json` 时默认值生效 |
| **S2** ✅ | ~~`config/params.json` 接入各模块~~ **已完成**（2026-12-06） | 13 个参数全部可覆盖 | executor/runner/progress/session/claims/ledger/step_run/reasoning_growth 九处接入。加了 `PAP_CONFIG` 环境变量做测试隔离（否则项目里放个 params.json 就会改全部测试行为，实测 5 个 runner 测试红） |
| **P0–P8** | **完整优化路线图**（无约束版）：评测基础设施 → 参数 BO → 真审查 → 工具 Pareto → Prompt → 长程 → 上下文 → 训练 → 元优化 | 用户要求：条件齐了就走这条 | 见 `docs/ROADMAP_FULL.md`。每阶段带解锁条件，未满足前置不进下一阶段。现实取舍见 `OPTIMIZATION_ROADMAP.md` |
| **D22** ✅ | **局部指标面板**：从 runs/tests 聚合 observe 效率 / mutate 精度 / 信封合规率 / 失败码分布 / token 效率 | 唯一能解决「评测信息量不足」的东西，D16/D17 都卡这 | 数据已在产生（`Result.turns/turn_tokens/fmt_errors/aborted/obs_rounds`），只差聚合。见 `docs/OPTIMIZATION_ROADMAP.md` |
| **D23** ✅ | ~~near-miss 金标 3–5 条~~ **已造 3 条**（2026-12-07） | g21 是唯一波动源，D16 因此标不出 | g21 是唯一有波动的金标，`informative` 全靠它；96% 通过率的集合没有标定价值 | 每条要写 base+test，成本中等。提案里的「边界回归采样 60/40 配比」可用 |
| **D21** ✅ | ~~门禁副作用门禁~~ **已完成**（2026-12-06） | `tools/check_db_side_effect.py` 已接入 run.sh | 反向验证时**又清空了一次库**（step 86→0）——验证破坏性检查必须在隔离副本做（当时 13 道；现以 run.sh 为准） |
| **D20** ✅ | ~~`observe` 硬上限 2 轮够不够~~ **已答：维持 2**（2026-12-07） | 我误把它当「总 observe 上限」，实际是**同目标重复**上限。第 1 次锚点、第 2 次全文、第 3 次起拒绝；提高只会重复同一份全文，无信息增量。cap 2 vs 4 实测无差别（refused 都是 0，实验未触发目标现象）。历史 44 次运行仅 4 次触发（9%）。真问题不是次数不够，是模型没换目标 | | T12 已结论 | g21 失败轨迹是 `observe×3 → observe_refused → no_code×2`。179 行文件模型想多看一次就没了。要么提到 3，要么让一次 NEED 能要多个函数（`parse_need` 已返回 list，但没引导模型这么用） |
| **D17 ◐** | **T8b 重测**：`MAX_BAD_RETRY` / `guard_budget` 用 ≥5 条金标 × n≥6 重做 | **guard_budget 已完成；`MAX_BAD_RETRY` 仍未重测** | 2026-12-07 已用 5 条 × n=6 × 2 配置（60 次）重测 `guard_budget`，维持 base=6（27/30 vs 26/30，见 `PARAM_SENSITIVITY.md` D17）。`MAX_BAD_RETRY` 唯一数据仍是 2026-12-04 的**单条金标 × n=2**（`experiments/out/param_sweep_model.json`），仍需 ≥5 条 × n≥6 |

#### 测法与判据（写下来，下次不用重想）

**D13 `claims.ttl_steps`**（准离线）
从历史 `claims` 表取每条 claim 从 `step` 到 `last_verified` 的存活步数，画分布。
- 若多数 claim 在 3 步内被 verify → 8 太宽松，TTL 没起到催促作用
- 若大量 claim 停在第 8 步才被判 STALE → 8 太紧，在误伤本来能完成的
- **判据**：找 ttl 使「误伤率」与「拖延率」同时低；至少要知道 8 落在分布的哪个位置

**D14 `reasoning_growth.WATCH/INFLATE`**（需真模型）
`ratio = 后半段 thinking 字符数 / 前半段`。要在**已知膨胀**与**已知不膨胀**的样本上跑。
- **判据**：已知膨胀样本的 ratio 应 ≥ WATCH，已知正常样本应 < WATCH。
  现在 1.8 / 2.5 没有做过这个对照，等于两条线是画上去的。

**D15 `step_run.BUDGET=5000`**（准离线）
读 `runs.tokens_out` 分布，算撞 5000 的比例。
- 撞限率 > 10% → 预算太紧，截断会丢内容
- 撞限率 < 1% → 死参数，可降可删
- **判据**：给出撞限率这一个数就够，不需要曲线

**D16 `ledger.test_roi(window)`**（纯离线，最便宜）
对 window ∈ {5, 10, 20, 40} 用同一批历史 `test_calls` 重算 ROI，
看 `<0.5` 判 ANXIETY 的翻转率。
- 翻转率 < 5% → 不敏感，10 够用
- 翻转率 > 20% → 窗口是决定性参数，必须标定
- **判据**：翻转率这一个数


---

## 二·五、目录整理（2026-12-06，已完成）

26 个模块收进 `pap/`，6 个散落 `.md` 归档。三道门禁全绿，218 测试通过。

**踩到并修好的三个坑**（记下来防重犯）：

1. `__file__` 路径：`HERE / "protocol"` 挪包后指错，要 `HERE.parent`
2. `gen_deps` 依赖图归零：`from pap import X` 的 module 名是 `pap`，只取第一段就 0 条边
3. `test_layer_boundary` **退化但仍为绿**：同样的取法让 A 层永远不依赖 B 层，
   测试通过但已经失效——这类「绿着失效」比红更危险

---

## 二·七、参数覆盖核对（2026-12-06）

按用户质问「是不是有几个参数没测」逐条扫，**结论：表里有 4 项过期标注，表外有 5 个参数从没进过表。**

### 过期标注（已修）

`PARAM_SENSITIVITY.md` 的敏感度分级表里，4 项还标着「待做」，实际全做完了：

| 参数 | 原标 | 实际 |
|---|---|---|
| `MAX_BAD_RETRY` | 待做 | T8b：测不出来 |
| `guard_budget` | 待做 | T8b：测不出来 |
| `verify.threshold=0.97` | 待做 | T8：死参数已删 |
| `kill rate 0.5` | 待做 | T8：已标定 |

### 表外参数（新补，从没讨论过）

扫 `pap/` 全部模块常量与函数默认值才发现的：

| 参数 | 现值 | 该不该测 |
|---|---|---|
| `claims.ttl_steps` | 8 | **最该测**：直接触发 C4→NARROW，而 8 是估的；T9 锚点链已修，TTL 值仍待 |
| `reasoning_growth.WATCH` | 1.8 | 推理膨胀第一道线，没标定 |
| `reasoning_growth.INFLATE` | 2.5 | 同上 |
| `step_run.BUDGET` | 5000 | 单步 token 预算 |
| `ledger.test_roi(window)` | 10 | ROI 窗口，`<0.5` 判 ANXIETY 禁测，窗口直接改结论 |

**不用测**：`KEYW=13`（列宽）、`meta_prefix(n=6)`（六字段）、`store.bump(n=1)`、`three_line_summary(limit=3)`。

### T11 定位

原先只在 TODO.md 有，`FUTURE_PROJECTS.md` 和 CHANGELOG 都没有——**等于没进版本规划**。
现已补进「版本外基础设施」表，并写明它不改变系统行为、页面不参与决策。

---

## 三、还没做的

| # | 任务 | 阻塞在哪 |
|---|---|---|
| **T12** ✅ | ~~大文件完成率~~ **已测：大文件不是问题**（2026-12-06） | 3 条 ≥150 行 × 3 次 = 7/9（78%）vs 中小文件 8/9（89%），**差 11 个百分点 < 40% 判据**。g21 是特例（`after_coupon` 出现 10 次 + 精确单行任务）→ 转 D20 |
| **T7 ✅** | ~~v1.7 上下文管理（可回溯压缩）~~ **已完成**（2026-12-19）：v1.7.0 runner 接入 + v1.7.1 historian + v1.7.2 压力/回收/存取 + v1.7.3 关键词检索；DSH 宿主适配另立 T23 | 见 [`T7_CONTEXT_PLAN.md`](./T7_CONTEXT_PLAN.md) |
| **T11 ✅** | 动态调参页面（已进 `FUTURE_PROJECTS` 版本外基础设施表） | 可独立做（T6 已完成） |
| **T13** ✅ | 审查归档：`pap/reviews.py`（只写）+ `pap/reviews_query.py`（读）+ `reviews/R###.md` + `INDEX.md`<br>**已完成**见第五节 | — |
| **T14 ✅** | **独立审查（用户定义的「自审查」）**：① `conf` 三档合成 ② 审查子 agent ③ 关键决策前 1/k 抽检<br>**验收含**：审查者必须读原始证据（diff / 测试结果 / hash），不读被审者自陈的 `PROGRESS.md` | 等 T13：没历史记录，k 只能靠估——正是 v1.5 治过的病。**现在只有「结构化自陈」，生成与审核没隔离** |
| **T9 ◐** | v2.0 引导提问（`ask` 类任务 + `REQUIREMENTS.md` 编号 + `claims` 的 `answer` 证据）<br>**v1/v2.0/v3 questioner 已落**：答案绑段、clarify 状态机、need 门、headless ASSUME、questioner 模块；**T15 初始规划 front-end 已接**；剩 T15 driver/执行前置 + D13 值；见 [`T9_ASK_PLAN.md`](./T9_ASK_PLAN.md) | T7 已完成；D13 值仍待 |
| **T23 ✅** | ~~DSH 对话上下文宿主适配~~ **已完成（每个对话可用）** | 见 [`T23_DSH_ADAPTER_PLAN.md`](./T23_DSH_ADAPTER_PLAN.md) |

> T15 / T10（以及 T19）已迁往 [`pap-longrun`](https://github.com/renzehao2011-sys/pap-longrun/blob/main/docs/TODO.md)。

### D5 完成记录（2026-12-06）

补了两条大文件金标，和 g21 不同域，避免同质：

| 金标 | 行数 | 域 | 植入的 bug | 起始 | 变异 |
|---|---|---|---|---|---|
| **g22_access_log** | 192 | 访问日志聚合 | `error_rate` 把 4xx 也算进错误率（运营口径只算 5xx） | 2 failed | 28/28 |
| **g23_task_queue** | 203 | 任务队列重试 | `next_delay` 指数退避起跳晚一档（`2**attempts` 应为 `2**(attempts-1)`） | 2 failed | 37/37 |

**两个 bug 都设计成「数值必须能区分」**：

- g22：4 条异常记录里 2 条 5xx → 正确 33.33%，错误 66.67%
- g23：第一次重试 → 正确 1.0 秒，错误 2.0 秒

**造的过程中踩了两个坑**（都是自己写错，不是代码问题）：

1. 用 `sed` 全局替换 `>= 400`，误伤了 `by_path` 里本来就该用 400 的那行。
   后来改成带上下文精确替换，并把两个函数的口径差异写进 docstring。
2. `test_run_once_retry_then_dead` 多跑两轮后 `seq[-1]` 是 `idle` 不是 `dead`。
   改成断言前 MAX_ATTEMPTS 项的完整序列。

现在金标数现查（`golden/cases/`；写这段时是 23 条），**≥150 行有 3 条**。T12（大文件完成率归因）可以开始了。

### 第 0 批完成记录（2026-12-06）

| 项 | 做了什么 |
|---|---|
| D8 | 待办源合并为单一真相源 |
| D3 | CHANGELOG 的 `[Unreleased]` 改为「将发 v1.5.1」，写明 **v1.7 留给上下文管理**，不装参数扫描的尾巴（后注：v1.6 最终装了参数与 Heavy，上下文管理顺延到 v1.7） |
| D1 | 补 `[v1.5.0]` 段：`ANCHOR_MIN_LINES` 拐点表（20–100 等价，150 时 +80%） |
| D4 | README 中英双版加「参数默认值怎么定的」表，指向 `PARAM_SENSITIVITY.md` |

顺手修掉的过期数字：金标 20→21、版本表补 v1.3–v1.5、error-dataset 计数 15/3→19/5。

### T13 完成记录（2026-12-06）

`pap/reviews.py`（只写）+ `pap/reviews_query.py`（读，物理分开）+ `tests/test_reviews.py` 10 条。

**核心价值**：`runs` 表那条 `v.line()[:200]` 实测 199 字节，七项 checks 加一条 reason 就截断。
归档装得下全部结构（七项 + reasons + mandate + diff --stat + progress 原文）。

**只记不改判的三道保险**：
1. `reviews.py` 不 import `reviews_query`，也不导出任何读函数（测试守）
2. `gen_deps` 断言：`audit`/`pipeline`/`runner`/`step_run`/`executor` 不得依赖 `reviews_query`
3. 断言做过反向验证：故意让 `audit` 依赖它 → 退出码 1

**踩到一个空转**：新增两个模块时忘了加进 `gen_deps` 的 `LAYERS`，
于是 `edges["audit"] & {"reviews_query"}` 永远为空——断言会永远绿。补上后 26 模块。

### T8b 定论（已被 D17 部分推翻）

T8b 用 g21 单条 × n=2 得到「测不出来」，方差压过信号。
**D17 已用 5 条 × n=6 × 2 配置（60 次）重测 `guard_budget`**：27/30 vs 26/30，维持 base=6。
`MAX_BAD_RETRY` 仍未重测（唯一数据：单条 × n=2）——见 D17 ◐。

---

## 三·五、错误 → 门禁（T16/T17 的口径）

**「记下来的错误，要么变成装置，要么变成流程。只躺着就是没有。」**

全表见 [`docs/ERR_TO_GATE.md`](./ERR_TO_GATE.md)（**2026-12-06 的 22 条快照，未按现在 31 条错误集重算**，不能当现状覆盖率引用）。逐条测试守护见 [`docs/ERR_TO_TEST.md`](./ERR_TO_TEST.md)。

### 原「待补的 5 条」——已处理

2026-12-18 复核：ERR-008 / ERR-010 / ERR-001 已有 pytest 守护，ERR-018 有 `section_sweep --selfcheck`（见 `ERR_TO_TEST.md`）；ERR-016 是一次性迁移，靠流程（迁移后 `diff -rq`），不补独立门禁。这里不再列「待补」。

### 每批收尾的固定动作（T17）

1. 扫 `error-dataset/errors/` 里 `Open` 的条目
2. 对每条问：**「下次同样的错，有什么装置能立刻拦住？」**
3. 能 → 补门禁，删掉 ERR_TO_GATE 对应行
4. 不能 → 写进 `GOLDEN_SOP` checklist，注明为什么机器判不了
5. 更新覆盖率数字

---

## 四、执行顺序

```
第 0 批  止血（都很快，互相独立）
  D8  待办源合并 ✅ 已完成
  D3  修版号冲突 ✅ 已完成
  D1  补 v1.5.0 段 ✅ 已完成
  D4  README 引用参数结论 ✅ 已完成
        ↓
第 0.5 批  记录先行（零判定改动，解锁 T14）
  T13 审查归档 ✅ 已完成（10 条测试 + gen_deps 断言，反向验证会红）
        ↓
第 1 批  补样本（解锁 T12）
  D5  大文件金标 1 → 3 条 ✅ 已完成（g22 192 行 / g23 203 行）
        ↓
第 1.5 批  离线参数标定（不调模型，最便宜）+ 可并行的长等待实验
  D16 test_roi 窗口（判 ANXIETY 的那条线）
  D15 step_run.BUDGET 撞限率（读历史 tokens_out 分布）
  D18 c4_retention 重跑（30–60min 等待，可与其他任务并行跑）
        ↓
第 2 批  诊断
  T12  大文件完成率归因（3 条 × n≥6）
  D11  g04 成因复核（顺手，成本低）
  D13 claims.ttl_steps ← 必须在 T9 之前
        ↓
第 3 批  优化
  T7   v1.7 上下文管理
  T11  动态调参页面
  T14  审查触发（conf 合成 + 抽检；吃 T13 攒下的历史）
  D14  reasoning_growth 两道线（要真模型 thinking 样本）
  D17  T8b 重测（≥5 金标 × n≥6）← guard_budget 已完成；只剩 MAX_BAD_RETRY
        ↓
第 4 批  大项
  T9   v2.0 引导提问
  T15  v2.1 长任务自规划
  T10  v2.2 并行 agent ← 从 T9 之后挪到这里，见分叉 D
        ↓
收尾
  T16 已改为形状归并，不再逐条补门禁（见 ERROR_SHAPES.md）
  T17 扫错误集（流程，每批都做）
  D2  发 v1.5.1（打包本文件全部完成项；v1.7 留给上下文管理 T7）
  D7  g21 结论进基线
  D10 版本语义统一（PLAN_LONGTERM 标注作废）
  D6  CHECKLIST 补档（或写进不做清单）
```

---

## 五、待你定的分叉

### 分叉 A：D6 做不做

`docs/V1.3–V1.5_CHECKLIST.md` 是文档欠账。

- **checklist** = 「这一版怎么验的、错在哪」的记录，防重犯
- **SOP** = 「以后怎么做」的流程

下方「不做清单」排除的是后者。**建议：做**，压到收尾。

### 分叉 B：T11 插在哪

不依赖 T12。现在做能立刻用上（T6 曲线在手）；等 T12 后做能一次做全。
**建议：等 T12 之后。**

### 分叉 C：D9 已做（2026-12-06）

原判断「碰红线 1」是错读：红线 1 约束的是**默认调用的输出字节**，
不是代码不许改。参数化只是多开一条路，默认路径原样保留。

已交付：`build_system(sections=, overrides=)` + `system_sections()` + 12 条测试。
六个槽字节逐字节未变。

**遗留**：`runner.drive()` 还不接受 `system_kw`，接模型的扫描跑不了。
和 T12 一起做。

### 分叉 D：T15 和 T10 谁先（2026-12-06 新增）

T15（长任务自规划）和 T10（并行子 agent）都在 v2 尾段，抢同一个「最后一格」。

- **planner 先**：长跑是串行的，错了把 1 个错复制成 40 步。但先有 T13 归档，错在第 3 步就能被拦下
- **并行先**：吞吐立刻翻倍，但排序原则第 3 条写着「并行会把错误乘以并发数」

**建议：T15 先，T10 永远最后。** 依据是本文件自己的排序原则，不是新理由。

### 分叉 F：自审查到底算做了没（2026-12-06，用户指出）

**我原来的判断错了。** README 曾把「自审查」标成 ✅，理由是 `audit` 七问 + `verify`。
用户指出：自审查应该是**每个任务动态返回可信度 → 开子 agent 审查 → 关键决策前抽检**。

核对后的真实状态：

| 要素 | 现状 |
|---|---|
| 结构化自陈 | ✅ 有（模型写 PROGRESS，脚本核对内部一致性） |
| 生成/审核隔离 | ❌ **没有**，同一个 agent 写也自己核 |
| 独立审查 agent | ❌ 没有 |
| 可信度驱动抽检 | ❌ 没有 |

而且核查时抓到两个真问题：

1. **少写可以绕过**（已修）：只写 `G:` + `NOW: 完成`，不写 DONE → C2 判 `EMPTY`，
   动作判定只认 `== "FAIL"` → 判 `PROCEED`。现在 `EMPTY` + 声称完成 改为 `ASK_ME`。
2. **`profile_check` 的「生成/审核隔离」是假检查**（已修）：只查 `pap/runner.py` 存在。
   文件存在跟隔离毫无关系，却一直显示 ✓。现在如实标 ✗，并把「红线自查」与「能力状态」分开——
   前者缺一即红，后者不影响退出码。

**结论**：`T14` 才是用户说的那个「自审查」。它原来的描述只写了「conf 三档 + 抽检」，
没写「谁来审」，已补：审查子 agent 是**串行审核者**，不是并行子任务。

### 分叉 E：T13 放第 0.5 批还是收尾（2026-12-06 新增）

- **提前**：它零判定改动（只写不读），且 T14 的抽检比例、`conf` 三档边界全要历史数据才能定
- **收尾**：现在没有东西消费它，会让「已完成」表里多一条没人用的产物

**建议：提前**（已写进执行顺序第 0.5 批）。理由同 D9 的教训：基础设施晚做，后面的参数就只能靠估。

---

## 六、口径对照表（每条待办来自哪）

| 来源文件 | 日期 | 提供 | 处理 |
|---|---|---|---|
| `docs/TODO.md` | 12-06 | T 系列 + D1–D8 | **保留为主源** |
| `docs/FUTURE_PROJECTS.md` | 12-06 | v1.4–v2.2 设计 | ✅ 已降级为路线摘要，删掉已完成段 |
| `CHANGELOG.md` `[Unreleased]` | 12-04 | 3 条待办 | ✅ 已改为指向本文件 |
| `docs/V1.1_CHECKLIST.md:263` | 12-03 | 「5 次采样未做」 | ✅ 已就地标注作废（D12） |
| `docs/PARAM_DECISION_FUNCTIONS.md:31` | — | 「槽位没法参数扫描」 | 转为 D9（待定，见分叉 C） |
| `PLAN_LONGTERM.md`（手机） | 11-30 | 版本路线 | ✅ 已移入 `docs/archive/` 并加 `ARCHIVED-BY-PAP` 头注（git 历史保留旧版；无 `.bak` 文件） |
| `PLAN.md`（手机） | 11-23 | A4 g04 待查 | ✅ 已加归档头注；A4 转为 D11 |
| `experiments/*.py` 的 TODO | — | 生成任务模板用 | **不是债**，不处理 |

---

## 不做清单（明确排除）

| 项 | 为什么不做 |
|---|---|
| 缓存命中率继续优化 | 可命中的 v_project/v_rich 已贴结构天花板；v_lean 结构性零命中；历史读数仍缺归档原始 JSON（R7） |
| 工具列表继续裁剪 | 早期两条件 12→1 掉 4/30，但混入砍掉 observe/verify；R2 90 calls 只证明保留核心后删无关工具不掉 PASS，核心外智能选择仍待新实验 |
| 追求变异 kill rate 100% | 会逼出凑数断言，金标变成全量回归 |
| 补全七阶段金标 SOP | 只跑得动三阶段 |
| 5 次采样判稳定 | T8b 已证 n=5 不够（D12） |
| **让模型自报置信度当闸门** | `profile.RED_LINES` 已禁 `self_grade_pass` / `score_threshold_pass`；T8 实测 0.97 阈值不可用已删。置信度**只能当抽检权重，不能当判据**——能当判据的只有 `audit` 那七个可核对的断言 |

> 原先还有一行「重测 `MAX_BAD_RETRY` / `guard_budget` —— 不做」：D17 已重测
> `guard_budget`，`MAX_BAD_RETRY` 转为待办，所以它已从「不做清单」移除。
