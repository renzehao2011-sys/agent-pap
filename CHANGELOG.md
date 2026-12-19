# 变更记录

本项目从 `AgentCacheBoost` 独立出来，历史保留如下。

---

## [v1.6.1] - 2026-12-07

主题：**Heavy 包从空骨架做成可独立安装的子包。**

`docs/TWO_LINES.md §6` 早就定了「不是两个 repo，是同一个 repo 里两个目录」。
之前四个子目录全空，只有 README 和 requirements。这次把它做实。

### 三块可用

| 子目录 | 内容 | 行数 |
|---|---|---|
| `contract/` | `params.json` 的 schema + 校验（含版本对齐） | ~180 |
| `eval/` | 批量跑金标，算通过率 / 成本 / **区分度** | ~200 |
| `search/` | 网格 / 随机 / **贪心消融** | ~230 |
| `train/` | 接口与阻塞项说明（需要 GPU，未实现） | ~70 |

### 三个设计决定

1. **核心依赖为空**（`dependencies = []`）。`optuna`/`pymoo` 在 `[search]` extras，
   `torch` 在 `[train]` extras。Heavy 的核心能力全是标准库能做的。

2. **默认策略是贪心消融，不是贝叶斯。** TPE-BO 的前提是「评估便宜」，
   而本项目的评估是调 API：几秒到几十秒、还要花钱。这个前提下前 20 次采样
   和随机搜索没区别。ablation 是 `1 + m×(k-1)` 次，比全网格 `k^m` 省得多，
   而且**每条参数的影响能单独看**。

3. **参数必须标 `light_version`。** 同一组参数在 1.5.0 上最优，在 1.6.0 上可能有毒。
   `contract.validate()` 不一致直接报错。

### 契约一致性

`heavy/contract.SPEC`（15 个参数）与 `pap/config.OVERRIDABLE` **键集合必须完全相同**，
`tests/test_contract_sync.py` 强制。多一个：发布了但 Light 不认；少一个：Light 支持但 Heavy 不产出。

### 踩到既有测试

模块落地后 `tests/test_heavy_fallback.py` 立刻红了 —— 它本来就在，骨架阶段是绿的。
§11 要求每个 Heavy 模块声明在 Light 下的降级实现：

| 模块 | 降级到 | 语义 |
|---|---|---|
| `eval/batch.py` | `golden/run.py` | `equivalent` |
| `search/grid.py` | `config/params.json` | `equivalent` |

### 整理仓库

- `demo.db` 被 track 了（`.gitignore` 只写了 `app.db`），已移除并加进忽略
- `errors/`（v0.9 老档案）与 `error-dataset` 对应，但**新仓反而更小**
  （6 条里 5 条字数更少）—— 是重写不是搬运，旧版有它没保留的细节。不删，加归档说明

### 未验证的一条

`pip install ./heavy` **没有在本机验证过** —— 本机没有 setuptools，离线装不上。
`tests/test_heavy_package.py` 验的是结构、元数据、版本同步、依赖为空、可 import。
真正构建 wheel 要在能联网的机器上跑一次。

### 测试

317 → 335。

---

## [Unreleased] · 将发 v1.7.0

> **待办不写在这里。** 执行清单见 [`docs/TODO.md`](./docs/TODO.md)，
> 路线设计见 [`docs/FUTURE_PROJECTS.md`](./docs/FUTURE_PROJECTS.md)。

v1.7 留给上下文管理（T7）与长任务（T15）。

### T7 v1.7.0：可回溯上下文底座（进行中，未发版）

- `ContextArchive` 原文只追加、id/§E 指针可精确 expand；baseline 预算按
  importance/新旧选择、omitted 显式；保护窗口按 token。
- runner 观察接归档：obs 暴露 L0 tag / L1 summary，L2 锚点 / L3 全文沿用
  两段式；每轮按 `context_budget_tokens` 选 L3，预算外的进 `omitted`；
  `need: observe §E<n>§` 显式取回，且不会被预算挡住。
- `context_policy` 的 claims/progress/audit 信号注入 archive（pin/boost/保护窗口），
  新增 `context_budget_tokens`、`context_protected_tokens` 两个参数。
- 不做 LLM 压缩；historian 留给 v1.7.1。

### T7 v1.7.1：historian 压缩摘要（进行中，未发版）

- 新增 `pap/historian.py`：`p1`–`p4` 一次生成、importance/facts/events 校验；
  模型调用由调用方注入，测试用 stub，不调真模型。
- 一次 repair：只有非法输出才重试一次；两次都失败 fail-closed，不改 archive，
  只返回明确 reason 与 token 成本。
- `compact_with_historian` 只在摘要验证成功后写入 compartment；
  `§C<n>§` 直接 expand 被覆盖条目的原始 transcript，不依赖内部日志 seq。
- compartment 增加 facts/events 与序列化；旧档案仍可读、旧 `§E` 指针仍可 expand。

### T22：会话交接 v1

- TODO 大步骤边界支持 `<!-- handoff ... -->` 注释；`tools/handoff_summary.py`
  生成当前进度 / 决策与原因 / 为什么这么解 / 踩坑 / 下一步隐含约束。
- 工作区 `AGENTS.md` 在对话收尾时强制落盘迁移摘要；DSH 技能名修正为
  `dsh-context-handoff`（kebab-case 才会被加载）。

### T9 v1/v2.0：answer 锚点 + 澄清状态机（进行中，未发版）

- 新增 `pap/requirements.py`：解析 `REQUIREMENTS.md` 的 `A1/A2…` 段；
  `claims.evidence_hash` 支持 `path#anchor`，answer 只绑 `#A3` 这一段。
- `answer` 证据可带文件 hash 进 BACKED；改 A2 不使 A1 降 STALE，改 A1 才降。
- `clarify` 状态机：最多 3 问、字段/选项/默认值校验；答案写 `REQUIREMENTS.md`
  与 answer claim；`need: [A1]` 缺号进 `E_NEED_MISSING`；`IR.ambiguity` 非空
  runner 不开工；无人回答时写 `ASSUME` + `ASK_QUEUE.md`。
- D13 的机制部分已完成；`claims.ttl_steps` 数值仍待真实使用数据，T15 接线仍未开始。

### T9 v3：planner questioner（实现已落，未发版）

- 新增 `pap/questioner.py`：从任务、源码锚点、已有 REQUIREMENTS 和当前
  plan/gaps 生成结构化候选问题；不设全局问题数上限，可按轮设 `max_questions`；
  只产出候选，校验与落盘仍由 clarify 负责。
- 输出经 `clarify.parse_questions` 校验；模型不预分配 ID，由 clarify 按现有编号
  统一分配；非法输出抛 `QuestionerOutputError`，不写需求、不启动 runner。
- 默认使用 compiler 档模型；测试注入 `call` 不联网；当前尚未接进 run_task/T15。

### T7 v1.7.2：压力与回收（实现已落，未发版）

- 新增 `pap/pressure.py`：token 压力读数、defer/execute/force 三档、
  假定窗口、`clamp(window × 5%, 8k, 64k)` 保护窗口。
- `ContextArchive.protected_ids` 增加 `min_count`，支持至少保护最新 N 条；
  已知窗口时再叠加 token 保护窗口。
- runner 已接压力读数：execute 将 L3 渲染预算减半，force 归零，omitted
  仍显式；保护窗口/保护计数用于回收保护，不影响普通预算选择。
- `ContextArchive.pending_reclaim` 回收队列：defer 排队，execute/force 才 land；
  force 再 drop 保护窗口外 live expanded 条目；队列随档案序列化，旧指针可 expand。
- `ContextArchive.save/load` 原子存取；坏档/未知 schema fail-loud；加载后队列与
  drop 状态保留。`Result` 记录每次模型调用的 prefix hash/复用。
- runner 本身不自动落盘 archive；需要崩溃恢复的上层（T15）负责保存/加载。

### T7 v1.7.3：按需检索（实现已落，未发版）

- `ContextArchive.search`：关键词匹配 entry 与 compartment（p1–p4 / facts / events），
  只返回 snippet + 指针，不向量；预算放不下的命中进 `omitted`。
- runner 支持 `need: search <关键词>`，结果进入 user 的 `search=`；模型再用
  `need: observe §E/§C` 按需 expand。
- T7 的 v1.7.0–v1.7.3 轴全部落完；DSH 对话宿主适配另记 T23，不在 T7 内核内。

### T23 DSH 宿主适配 spike（未发版）

- 新增 `dsh/t7-context/` Host-only Cordis bundle：监听 `session/event` /
  `agent/pre-step`，归档 tool/result、读取 DSH tokenMeter 压力、在 force 带
  把旧 tool/result 替换为 T7 占位符，并注册 `t7_context` 搜索/展开工具。
- 已安装到当前 web profile；`t7_context` 的 search/expand 已在独立 subagent
  会话 live 验证；修复了 `t7_context` 自身结果被 archive 归档的反馈环。
- 受控 live force：9 条 archive 上 flush drop 6 条，search/expand/stats 仍
  保留 9 条原文；随后打开 `reclaim=true`。
- execute 带队列由 `t7_context drop` 入队、execute band 自动 land；保护集合
  只算 archive 节点，排除 `t7_context` 自身结果。historian / 自动 hint 仍未做。
- 按用户验收范围（每个对话都能用、不做 sidecar）T23 记为完成；historian /
  自动 hint 等保留为可选后续。

---

## [v1.6.0] - 2026-12-07

主题：**把「参数能不能调」这件事做完，并把三处静默失效变成可见。**

v1.5.1 原定只装参数敏感性扫描。实际做下来发现三件事都不是「调个值」，
而是「指标语义错了」或「信号根本不可见」，所以升到小版本。

### 参数全部可覆盖，且有界面（S2 + T11）

- 13 个参数全部支持 `config/params.json` 覆盖，`tools/params_page.py`
  生成静态调参页（14 个控件，零模型调用，只预演不写回）
- `tests/test_params_page.py` 双向一致：`OVERRIDABLE` 有的必须在页面里有，
  页面里有的必须在 `OVERRIDABLE` 里。**这条测试抓到过两次漏加**
  （`observe_repeat`、`scope_warn_lines`）

### 参数标定（60 次以上的对照实验）

| 参数 | 结论 | 依据 |
|---|---|---|
| `guard_budget` | **维持 base=6**（实际 8 轮） | 60 次：base=6 27/30，base=10 26/30。多给轮次救回 1 次撞限，但格式错乱多了 2 次，且失败更慢 |
| `observe_repeat` | **维持 2** | 语义被误解过：它是「同目标重复上限」不是「总 observe 上限」。第 1 次锚点、第 2 次全文、第 3 次起拒绝。提高只会重复同一份全文 |
| D16 `test_roi` | **撤回标定** | w40 在 6–19% 之间乱跳，上一轮「标定完成」不成立 |
| D15 `tokens_out` | 8000 定案 | 5000 档命中率 14.6%，8000 档 6.2% |

**所有结论都标了样本量。** `guard_budget` 那条明确写着
「n=6/配置，-3pp 在噪声内，只能说明没有明显改善，不能说明更差」。

### 三处静默失效变可见

**1. 记账：静态对，数据可能是 0（D19 加强）**

`check_ledger_honesty.py` 查代码形状（token 只能来自 `Result.tokens_out`），
但 ERR-023 的前半段正是「代码写对了，数据全是 0」。新增
`check_ledger_tokens.py` 查实际数据：调过模型的 kind 令牌必须 > 0，
不调模型的（audit/demo/compile/handoff）0 是诚实的。**新增 kind 默认要求 >0**——
逼人显式声明，而不是默默放过。

**2. 改动范围：模型会重写整个函数（D24）**

`Result.scope_warns` 记录单次改动超过 `scope_warn_lines`（默认 10 行）的函数。

起因是 g21 的通过率一直明显低于同期其它金标。查下去发现它**不是难，是双峰**：
PASS 全是 3 轮（老实只改目标行），FAIL 全是 8–16 轮（重写整个 `settle()`，
顺手把 `shipping_fee` 的入参改坏）。

| 结果 | 首次 mut 改动行数 |
|---|---|
| PASS × 4 | 3 行 |
| PASS × 1 | 28 行 |
| FAIL × 1 | 33 行 |

**只归因，不改判定** —— 改判定会让它从「能力问题」变成「机制问题」。

**3. 实验形状：减法组必须真的更短（ERR-018）**

`section_sweep.py --selfcheck`：所有减法组字节必须少于 full，控制律阶梯必须单调。
挂到 `--model` 之前 —— 拿一张方向反了的矩阵去调模型，比不调更糟。

### 金标：1 个波动源变成 3 个

23 → 26 条。新增三条 near-miss，起始都 2 failed、变异 100%：

| 金标 | 行数 | 通过率（n=3） | 干扰 |
|---|---|---|---|
| g24_similar_vars | 161 | 2/3 | `total_amount` 出现 7 次 |
| g25_base_override | 175 | 3/3 | `area()` 出现 7 次 |
| g26_order_matter | 166 | 2/3 | `base_charge` 出现 7 次 |

**三条行数几乎一样，通过率 67% / 100% / 67%。**
难度不由行数决定，由「任务的可诊断性」决定 —— g25 的两个函数体长得一模一样，
对比一眼就看出来；g24/g26 的错误藏在语义里，只能靠测试反馈定位。

### 门禁 13 → 14 道

新增 `check_ledger_tokens.py`。README 的门禁表原来只列 11 行而 run.sh 有 13 道——
**表本身就不一致**，这次补全到 14 行。

### 记录

- ERR-027：`mut` 只支持模块级函数，改类方法必然失败（造 g25 时发现）
- D24 记入 `docs/PARAM_SENSITIVITY.md`：g21 双峰的完整归因
- T17 首轮扫描：80 条未勾预防项里，15 条其实早已实现（只是没勾），
  唯一真没做的 ERR-018 已补并反向验证

### 测试

299 → 315。新增 `test_scope_warn.py`(6)、`test_ledger_tokens.py`(7)、
`test_section_sweep_selfcheck.py`(3)。

---

## [v1.5.0] - 2026-12-04

### 参数敏感性扫描（第一阶段）

之前 33 个实验脚本**全是 A/B 单点对比**，没有一个做参数扫描——
`ANCHOR_MIN_LINES = 40`、`MAX_DETAIL_BYTES = 8000`、`BIG_FILE_LINES = 150`、`THRESHOLD = 0.70`
**全是估的**。

### 结论：`ANCHOR_MIN_LINES` 不敏感

样本：`executor.py` / `runner.py` / `build_system.py` / `llm.py`（真实文件）

| 阈值 | 首次合计字节 | 相对变化 |
|---|---|---|
| 20 / 40 / 60 / 100 | 6098 | 0% |
| 150 | 10974 | **+80%** |
| 250 | 17919 | **+194%** |

**拐点在 100–150 之间。默认值 40 落在一个很宽的安全区（20–100 完全等价）。**

往小调无收益，往大调成本立刻涨 80% 以上。**保持 40，不需要调整。**

这条结论本身的价值：**知道它不敏感，以后不用为它纠结。**

---

## [v1.4.0] - 2026-12-04

### 分档机制：保守档 / 标准档

判据一条：**做错了失败是「立刻能发现」还是「静默扩散」？**

三类优化的静默失败：
- **上下文**激进 → 约束被裁掉，AI「忘了刚说过什么」，不报错只是变不一致
- **自审查**激进 → 恒真断言、伪验证、伪造「已验证」全从这里长出来
- **工具剪枝**激进 → 真需要的被砍，要么说「做不到」，要么静默降质

保守档 = 默认不删、不裁、保留退路，只做「错了立刻能发现、能一键回滚」的动作。

### 三条红线（任何档位都不放行）
1. 生成者和审核者不得同一上下文
2. 金标/关键结论不许无出处、不许无双向验证
3. 任何「看起来能过」的验证，先问注入错误会不会红

### Added
- `profile.py` — `PAP_PROFILE` 默认 `conservative`；7 个危险动作，3 个是红线
- `tools/profile_check.py` — 扫「直接做危险动作没走 allow()」的调用点
- `tests/test_profile.py`（7 条）— 含「未登记动作默认禁止」
- `docs/GRADED_OPTIMIZATION.md` — 两档完整清单
- `docs/FUTURE_PROJECTS.md` — 按「先暴露风险，后放大吞吐」重排

### 关键设计
**未登记的动作默认禁止** —— 默认放行正是静默扩散的来源。

### 结果
- 206 测试全绿，`run.sh` 十道变十一项

---

## [v1.3.0] - 2026-12-04

### 链路审计：找「优化过程中丢了什么」

三处静默缺陷形状相同——**A 传给 B，B 没收到，日志一切正常**。做成扫描：

| 规则 | 形状 | 真实案例 |
|---|---|---|
| `CHAIN-KEYS` | `槽位 = list(dict)` | ERR-007 只拿到路径名 |
| `CHAIN-INTERNAL` | 逐个列举内部键排除 | ERR-008 内部键漏进上下文 |
| `CHAIN-BOOL` | 成功返回不含「改了什么」 | ERR-009 分不清替换与新增 |
| `CHAIN-TAUTO` | 恒真断言 | ERR-015 |

### Fixed
- `executor.py` 三个成功返回点补 `action: replaced / added` —— 扫描出来的真问题

### 规则第一版是失败的

第一版报 32 处，29 处是 `sorted()` / `list(prefix)` 的误报。
**规则太宽的扫描器没人会看。** 收窄后只剩 3 处，3 处全真。

### 新增
- `tools/chain_audit.py`（110 文件扫描，0 可疑）
- `tests/test_chain_audit.py`（8 条）— 用真实错误写法验证能命中，用正确写法验证不误报
- `run.sh` 从九道变十道

### 结果
- 199 测试全绿

详见 `docs/FUTURE_PROJECTS.md`。

---

## [v1.2.4] - 2026-12-04

### 三处静默缺陷全修，基线 60/60

三处缺陷的共同点：**信息在链路上丢了，而日志看起来一切正常。**

1. **`bad_source_retry` 原因不回填** — 模型盲猜 5 次，178 次重试全在同一个坑
2. **写错函数名被当「新增」** — 静默追加进文件，返回 `applied: True`
3. **`ctx_delta["delta"] = list(expand)` 只传键不传值** — 模型看不到任何 >40 行文件的正文

### Fixed
- `list(expand)` → `[expand[k] for k in expand]`
- `ctx` 过滤所有 `__` 开头的内部键（原来只排除 `__same__`）
- 新增 `tests/test_context_hygiene.py` 锁死这两类

### Added
- `tools/mutation_check.py` — **变异测试**：把代码故意改坏，看断言会不会红
- `docs/RECORDING.md` — 记录规范（四类判据 + 三硬规矩）
- `docs/FUTURE_PROJECTS.md` — 后续两个项目的复用点与适配约束

### Result
- 基线 **60/60 = 100%**（n=60，872 秒），全部 `verify: PASS(1.000)`
- 变异测试 259/262 = 99%（全量）、68/68 = 100%（门禁采样）
- 191 测试全绿，`run.sh` 从八道变九道

---

## [v1.2.3] - 2026-12-04

### Fixed
- `executor.replace_function` 函数名写错时被当成「新增」静默追加，改为报 `wrong_func_name` 并回填原因

---

## [v1.2.2] - 2026-12-04

### Fixed
- `bad_source_retry` 原因不回填，模型在同一错误上重试 5 次
- 链路：`obs_ctx["__error__"]` → `ctx_delta["error"]` → `build_user` 渲染 `error=`

### Result
- 基线 29/60 = 48% → 54/60 = 90%（14 条改善，0 条退步）

---

## [v1.2.0] - 2026-12-03

### Added
- 20 条金标五步记录（compile/route/assemble/execute/record）
- `golden/repeat.py` 双指标：`p1 = passes/total`、`P3 = 成功组数/总组数`

### Changed
- 接真模型：`pipeline --model` 委派 `runner.drive`

---

## [v1.1.0] - 2026-12-03

### Added
- `observe` 同一目标硬上限 2 轮
- `unsupported` 细分：`no_code_block` / `no_target` / `bad_source`
- `set_docstring` 与 `HINT` 简写

### Result
- g16：0/3 → 5/5；g05/g11：0/3 → 2/3

---

## [v1.0.0] - 2026-12-03

### Added
- 越层依赖 7 → 0（router 不再 import pipeline，compiler/session 脱离 L3）
- 四条报告进协议，system 字节变化 0 B
- `envelope.check_report()` 与 `literal_template`

### Result
- 179 测试全绿

---

## [v0.0.2] - 2026-11-22

### Added
- **第一次 dsh-go 适配**：`dsh/` 目录
  - `dsh/skills/dsh_context_handoff` — 上下文交接技能
  - `dsh/skills/dsh_ui_anchors` — 界面锚点技能
  - `dsh/dsh-go-plugin/local-cache-gauge` — 本地缓存计量插件

这一版开始，项目从「只有定位」变成「有可安装的适配件」。

---

## [v0.0.1] - 2026-11-22

### Added
- 项目最初四个文件：`LICENSE`、`README.md`、`CHANGELOG.md`、`.gitignore`

这一版还没有任何代码，只有项目的定位与声明。

---

## v0.9（历史，在 AgentCacheBoost 内）

- 协议实验仓：24 模块、162 测试全绿
- `docs/DEPENDENCY.md` 自动生成依赖图（扫出 7 处越层依赖）
- `acceptance.py` A 类验收（四条报告 + 三条检查 + 反证）
- `errors/` 六个教训 e01–e06（已迁移至 [error-dataset](https://github.com/renzehao2011-sys/error-dataset)）
