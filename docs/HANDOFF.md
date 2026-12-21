# 交接书 · agent-pap

> **给接手的 AI 的说明书。** 先读完这一页，再动手。
>
> 生成时间：2026-12-10 ｜ 版本 v1.6.1 ｜ 475 测试 ｜ 19 道门禁

---

## 0. 第一件事：先读错误集

**在做任何改动之前，先读 [`error-dataset`](https://github.com/renzehao2011-sys/error-dataset) 仓库的 31 条 ERR。**

理由：这个项目**大部分坑都踩过了**，而且每一条都有编号、有现象原文、有根因、有预防清单。
不读就动手，等于把已经付过学费的错误重犯一遍。

```bash
git clone https://github.com/renzehao2011-sys/error-dataset
cd error-dataset
cat SPEC.md                 # 错误档案的格式约定
cat errors/README.md        # 31 条的索引
```

**31 条的摘要在本文 §7**，可以当速查表。但**摘要不能替代原文** ——
原文里有当时的完整报错和取舍，摘要里没有。

---

## 1. 这是什么项目

**Personal Agent Protocol（PAP）**：一套让 AI 稳定干活的协议框架。

**核心主张**：把「怎么让模型干活」拆成六件事分别优化 ——
Prompt / 输出 / 上下文管理 / 工具剪枝 / 缓存命中 / 自审查。

**实测结论**（不要重新发明）：
- system 段早期单轮切除：2100B 0/3 → 705B 3/3（每变体 n=3；V2/V3 同字节，2/3 与 3/3 是波动）；当前 686B `v_lean` 不在该批条件里（见 `docs/EARLY_OPTIMIZATION_AUDIT.md`）
- 工具剪枝早期负结果（单次、且 observe/verify 被一起砍，待复核）：
  12 工具 30/30 → 1 工具 26/30（同前）
- 缓存有结构上限 `(blocks-1)/blocks`，`v_project` 已到 0.674/0.667；`v_lean` 686B 只有 1 块，结构性零命中

---

## 2. 目录结构

```
agent-pap/
├── pap/                    核心包（33 个模块，分层见 §3）
├── protocol/v1.yaml         协议定义：control_law / 信封 / 预算 / 审计阈值
├── golden/
│   ├── cases/*.json         26 条金标任务
│   ├── run.py               单条跑 + 五步记录
│   └── repeat.py            重复度量
├── tests/                  475 个测试
├── tools/                  19 道门禁里的 13 道 + 自检工具
├── experiments/            44 个实验脚本
│   └── out/                 结果 JSON + log.tsv（实验日志）
├── heavy/                  Heavy 线（可独立安装，见 §6）
├── docs/                   设计文档（见 §4）
├── run.sh                  **总门禁**：19 道，必须 exit 0
└── app.db                  运行账本（SQLite）
```

### 关键文件

| 文件 | 为什么重要 |
|---|---|
| `run.sh` | 19 道门禁。**任何改动后必须跑，exit=0 才算完** |
| `protocol/v1.yaml` | 协议唯一来源。改了要跑 `snapshot_tool.py --write` |
| `pap/build_system.py` | **字节冻结**。改动会让 686B 等六个槽位漂移，快照门禁会红 |
| `docs/TODO.md` | **唯一的待办真相源**。任何"我接下来做什么"只看这个 |
| `docs/PLANNING.md` | 五份规划文档的分工与依赖顺序 |

---

## 3. 依赖分层（改代码前必看）

| 层 | 职责 | 模块 |
|---|---|---|
| **L0** 契约（字节冻结） | system 段组装、信封解析 | `build_system.py` `envelope.py` |
| **L1** 编译与路由 | 自然语言 → IR → 派发 | `compiler.py` `router.py` `session.py` |
| **L2** 执行闭环 | observe → act → verify、上下文归档/摘要/压力 | `runner.py` `executor.py` `code_anchors.py` `llm.py` `runner_dual.py` `context.py` `historian.py` `pressure.py` |
| **L3** 状态与证据 | 账本、claims、需求锚点、进度、审计 | `store.py` `claims.py` `requirements.py` `ledger.py` `progress.py` `audit.py` `handoff.py` `notify.py` |
| **L4** 工具与质检 | 剪枝、骨架质量、思考量、保留信号、需求澄清 | `select_tools.py` `skel_quality.py` `reasoning_growth.py` `context_policy.py` `clarify.py` |
| **L5** 入口 | 全链路、回归、自检 | `pipeline.py` `regress.py` `gate_selfcheck.py` `step_run.py` |

**铁律：低层不许 import 高层。** 由 `tests/test_layer_boundary.py` 强制。
依赖图由 `tools/gen_deps.py` 生成到 `docs/DEPENDENCY.md`（33 模块 / 82 条边）。

**白名单例外**（刻意保留，别当 bug 修）：
`(router, claims)` `(router, ledger)` `(router, store)` —— Watchdog 判 drift 要读。

---

## 4. 文档地图（规划别混）

| 文档 | 管什么 |
|---|---|
| **`docs/TODO.md`** | **唯一待办真相源。** 8 项未完成全在这；T15/T19/T10 已迁 `pap-longrun` |
| `docs/PLANNING.md` | 五份规划的分工 + 版本排期 + 顺序不能反的 6 条 |
| `docs/FUTURE_PROJECTS.md` | 近期版本计划（v1.7–v2.2）的设计意图 |
| `docs/ROADMAP_FULL.md` | 远期 P0–P8（假设约束全解除） |
| `docs/TWO_LINES.md` | **轻重线**：Light（手机能跑）/ Heavy（离线调参） |
| `docs/OPTIMIZATION_ROADMAP.md` | 方法论评估：哪些算法能用/不适用、哪些早期结果待复核 |
| [`docs/SESSION_HANDOFF_PLAN.md`](./SESSION_HANDOFF_PLAN.md) | 会话交接：TODO `handoff` 注释 + 迁移摘要生成器；工作区 `AGENTS.md` 放收尾规则 |
| [`docs/T9_ASK_PLAN.md`](./T9_ASK_PLAN.md) | T9 引导提问分版：v1 answer 锚点 + v2.0 clarify + v3 questioner 模块已落；T15 接线 / D13 值待做 |
| [`docs/T23_DSH_ADAPTER_PLAN.md`](./T23_DSH_ADAPTER_PLAN.md) | T23 DSH 宿主适配 ✅（每个对话可用）：profile-wide 插件已装；historian/自动 hint 为可选后续 |
| [`docs/TOOL_PRUNING_RECHECK.md`](./TOOL_PRUNING_RECHECK.md) | 工具剪枝早期负结果的证据核对、混杂因素与复现设计；当前待复核 |
| [`docs/EARLY_NEGATIVE_RECHECK.md`](./EARLY_NEGATIVE_RECHECK.md) | H3：前期 7 条负结论的逐条清单、证据与预注册复查顺序 |

**容易搞混的三点**：
1. `TODO.md` 有两种视图（按分类 L/X/H、按来源 A–H），同一编号出现两次。**状态以 ✅ 为准，两处必须一致**，由 `tools/lint_todo.py` 强制
2. `ROADMAP_FULL` 的 P6 ≈ `FUTURE_PROJECTS` 的 v1.7，**是同一件事的两个编号**
3. `v1.6` 曾规划给上下文管理，实际做成了参数与 Heavy，**上下文管理顺延到 v1.7**

---

## 5. 现状（2026-12-10）

| 项 | 值 |
|---|---|
| 版本 | v1.6.1 |
| 测试 | **475 通过** |
| 门禁 | **19 道**（`bash run.sh`） |
| 金标 | 26 条（6 条 ≥150 行） |
| 参数 | 17 个全部可覆盖 |
| 错误档案 | 31 条 ERR + 5 AI-PAT + 3 ADR |
| 未完成 | **8 项**（`python3 tools/lint_todo.py --list`） |

### 19 道门禁

```
1  快照字节        tests/snapshot_tool.py --check
2  全链路          pap.pipeline --demo
3  裁判自检        pap.gate_selfcheck
4  假阳性          experiments/audit_fp.py
5  金标起始状态    tools/check_base_state.py
6  数字口径        tools/lint_numbers.py
7  TODO 一致       tools/lint_todo.py
8  记账代码形状    tools/check_ledger_honesty.py
9  记账实际数据    tools/check_ledger_tokens.py
10 门禁副作用      tools/check_db_side_effect.py
11 档位自检        tools/profile_check.py
12 实验日志        tools/check_exp_log.py
13 实验落盘        tools/check_experiments.py
14 并发与崩溃      experiments/concurrency_check.py
15 链路审计        tools/chain_audit.py
16 变异测试        tools/mutation_check.py --sample 3
17 金标规范        tools/lint_golden.py
18 审查质量        tools/qfp.py
19 全量测试        pytest tests -q
```

---

## 6. 两条线

| | **Light 线**（主线） | **Heavy 线**（可选） |
|---|---|---|
| 跑在哪 | 手机 / 树莓派 / 任何有 Python 的机器 | GPU 工作站 |
| 依赖 | **标准库 + pytest** | `optuna`/`pymoo`（search），`torch`（train，未实现） |
| 干什么 | 跑任务 | 离线调参、批量评测 |

**铁律：`pap/` 永远不许 import `heavy/`。** 由 `tests/test_line_boundary.py` 强制。
交界处只有文件：`config/params.json`、模型目录。

| Heavy 模块 | Light 降级 | 语义 |
|---|---|---|
| `eval/batch.py` | `golden/run.py` | `equivalent` |
| `search/grid.py` | 手改 `config/params.json` | `equivalent` |
| `train/` | 不存在 | `none`（训练出的模型 Light 用不了） |

---

## 7. 31 条错误摘要（**速查用，原文在 error-dataset**）

| # | 级 | 问题 | 状态 |
|---|---|---|---|
| 001 | S0 | 信封手写「测试全绿」，同一轮 verify 是 FAIL | Fixed |
| 002 | S1 | 把一次采样的 65% 写成「通过率」 | Fixed |
| 003 | S1 | 用 5 次采样判「稳过 / 稳挂」 | Fixed |
| 004 | S1 | `audit_fp.py` 从未成功运行过 | Fixed |
| 005 | S0 | 20 条金标里 4 条本身写错 | Fixed |
| 006 | S2 | 把波动归因到 temperature | Fixed |
| 007 | S0 | `delta=` 传给模型的是路径名不是内容 | Fixed |
| 008 | S2 | runner 内部键漏进模型上下文 | Fixed |
| 009 | S1 | 函数名写错被当成「新增函数」静默追加 | Fixed |
| 010 | S0 | `bad_source_retry` 原因不回填，模型同坑重试 5 次 | Fixed |
| 011 | S1 | `conftest.py` 缺失，14 次实验全无效 | Fixed |
| 012 | S1 | `store.bump()` 非原子，并发 40 次只记 23 | Fixed |
| 013 | S0 | 消融脚本硬编码 + 正则 bug，伪造出「0/3」 | Fixed |
| 014 | S2 | 60/60 被当成「稳定 100%」 | Open |
| 015 | — | 断言是 `if False else True`，永远通过 | Fixed |
| 016 | S2 | `tar --exclude='README.md'` 排除了所有目录的 README | Fixed |
| 017 | S1 | 重构后按模块名的装置静默归零，一个是守卫测试 | Fixed |
| 018 | S2 | 「去掉 X」写成「换成 X」，矩阵方向相反 | Fixed |
| 019 | S3 | 「十一项门禁」实际只有十道 | Fixed |
| 020 | S1 | 用 2 条金标判「参数测不出来」 | Fixed |
| 021 | S2 | 「结果不明确」写成「测不出来」，数字无留档 | Fixed |
| 022 | S1 | 「结构化自陈」当成「自审查」，还配了假检查 | Mitigated |
| 023 | S0 | 账本字段恒为 0，三层各自静默丢失 | Fixed |
| 024 | S0 | 每跑一次门禁就清空生产数据库 | Fixed |
| 025 | S1 | `pap/step_run.py` 从第一天就 import 不了 | Fixed |
| 026 | S2 | `roi_reckless: 2.0` 是死阈值，分支从不触发 | Disclosed |
| 027 | S2 | `mut` 只支持模块级函数，改类方法必然失败 | Disclosed |
| 028 | S1 | 改动只覆盖部分出口，测试全绿但主路径没生效 | Fixed |
| 029 | S1 | `claims.append` 拼 id 是 read-then-write，并发丢一半 | Fixed |
| 030 | S1 | `pipeline --model` 的 lambda 用了未定义变量 `m`，模型路径一跑就 NameError | Fixed |
| 031 | S1 | `golden/repeat.py` 的 `once()` 里 `task` 未定义，重复度量一跑就 NameError | Fixed |

**查「哪条错误由谁守着」**：
```bash
python3 tools/errlook.py            # 11 条由 pytest 守的
python3 tools/errlook.py ERR-007    # 查单条
```

---

## 8. 从这 31 条里提炼的 6 个模式（**最省时间的一节**）

这些不是总结，是**下次会再犯的地方**。

### 模式 1：代码存在 ≠ 代码执行

ERR-004 / 019 / 023 / 028 / 029 / 030 / 031 全族。

**判据**：写完一个检查/字段，问「它真的跑过了吗？在**哪条路径**上跑？」
- ERR-028：`code_hash` 加在函数末尾，但 `drive()` 有 12 处提前 return，成功路径走的是第 3 处
- ERR-023：字段加了，但调用方没传、中间层吞了、Result 里没有 —— 三层各自「没错」

### 模式 2：绿不等于有效

ERR-005 / 015 / 022 全族。

**判据**：任何「看起来能过」的验证步骤，**先问它注入错误会不会红**。
- 恒真断言 `if False else True` 永远绿
- 假检查（`profile_check` 一度只查配置存在）

### 模式 3：一次采样当结论

ERR-002 / 003 / 013 / 014 / 020 / 021 全族。

**判据**：写任何通过率前先问「n 是多少」。
- 本项目实测：同配置跑 6 次 PASS 3/6，轮次极差 11
- 金标 96% 通过率的集合**标不出任何参数差异**

### 模式 4：数字对，粒度错

ERR-002 / 023 / 028 全族。

**判据**：同一个指标在两个粒度下含义可能完全相反。
- `observe_repeat` 是「同目标重复上限」不是「总 observe 次数」
- `tokens_out` 是整任务累加，而预算 `BUDGET` 是单步 —— 拿累加值算撞限率，8 轮任务会被误判严重超限

### 模式 5：修一处，漏同族

ERR-012 / 029 同族。

**判据**：修一个 bug 时先问「**还有谁跟它长得一样**」。
- `store.bump` 和 `claims.append` 都是 read-then-write，同一天同一个人修的，但写法不同看不出是一类

### 模式 6：静默失效比报错危险

ERR-007 / 009 / 010 / 017 / 024 / 025 全族。

**判据**：任何「出错时返回默认值」的分支都要审。
- `list(d)` 只传键不传值 —— 模型还在跑，只是内容全是路径名
- 写错函数名被当「新增」—— 测试还是绿的

---

## 9. 三条红线（不能越）

| # | 红线 | 为什么 |
|---|---|---|
| 1 | **生成者和审核者不得同一上下文** | 同上下文自评 ≈ 没审 |
| 2 | **金标/关键结论不许无出处，不许无双向验证** | 单向验证只证明「对的时候绿」 |
| 3 | **任何验证步骤，先问注入错误会不会红** | 绿 ≠ 有效 |

**红线由代码硬检查，不由配置决定。** 见 `pap/profile.py` + `tools/profile_check.py`。

---

## 10. 操作手册

### 改代码后必须做的

```bash
bash run.sh                 # 19 道门禁，必须 exit=0
```

**只看 exit code，不要看末尾几行。** 本项目多次出现过「输出好看但 exit=1」。

### 改了 `protocol/v1.yaml` 或 `build_system.py`

```bash
python3 tests/snapshot_tool.py --write    # 重建快照
python3 tests/snapshot_tool.py --check    # 确认绿
```

**system 段字节是红线**：`v_lean 686 / v_simple 2100 / v_project 1943 / v_rich 3761 / v_agent 2134 / v_rescue 1996`。

### 加了测试

```bash
python3 tools/lint_counts.py    # 手动查（**不在 run.sh 里**了 —— 2026-12-18 按用户要求删掉这道门禁）
```

### 跑实验

```bash
# 实验脚本必须调 exp_log.record()，否则 check_exp_log 会红
python3 -m tools.exp_log --tail 5      # 看最近记录
```

一个合格的记录长这样：
```
2026-12-09T22:38:27  8372675  light L2  seed=none  eval=1ee183d4
    param  {"model":"deepseek-flash"}
    metric {"cases":1,"pass":1,"runs":1}
```

`seed=none` 是**诚实**的（真模型调用没有种子），不是偷懒。
**不要为了填满字段给个 0** —— 那会让「没设」和「设了 0」永远分不清。

### 真模型调用

```bash
export PAP_API_KEY=... PAP_BASE_URL=https://api.deepseek.com/v1 PAP_OFFLINE=0
```

默认 `PAP_OFFLINE=1`（离线模式，不花钱）。

---

## 11. 下一步（8 项未完成）

**按依赖顺序**：

| 批 | 项 | 缺什么 |
|---|---|---|
| 缺数据 | `D13` claims ttl 标定 | 库里只有 4 条 claims，需真实使用历史 |
| 缺数据 | `D14` reasoning_growth 阈值 | 需长思考样本 |
| 缺数据 | `D16` test_roi 窗口标定 | 需 200+ step 交织数据（现 94），之前误标 ✅ 已拆回 |
| 要跑实验 | `D17` T8b 重测（◐） | `guard_budget` 已重测；`MAX_BAD_RETRY` 仍需 ≥5 条金标 × n≥6 |
| 要跑实验 | `H1` 任务粒度治字段漂移 | ~10 次真模型调用 |
| 要跑实验 | `H2` 任务粒度是否触及「不出码」 | ~15 次，必须报三态 |
| 要跑实验 | `H3` 前期负结论复查（R1–R7） | 清单见 [`EARLY_NEGATIVE_RECHECK.md`](./EARLY_NEGATIVE_RECHECK.md)；每条先在当前错误集/门禁下预注册，旧 JSON 不能直接当结论 |
| 架构 | `T9` v2.0 引导提问（◐ v1/v2.0/v3 questioner 已落） | `answer` 锚点 + clarify/need/runner guard/headless + questioner 模块已落；T15 初始规划 front-end 已接；剩 T15 driver/执行前置 + **D13 值**；计划见 [`docs/T9_ASK_PLAN.md`](./T9_ASK_PLAN.md) |

> `T15` / `T19` / `T10` 已迁往 [`pap-longrun`](https://github.com/renzehao2011-sys/pap-longrun/blob/main/docs/TODO.md)（2026-12-19）；本仓不再有这三项。

**T7 / T20 / T21 / T22 / T23 已完成（2026-12-19）；剩余 8 项缺数据、要实验或改架构。** 上一批（S3/T18/D19/D23）也都做完了。

---

## 12. 给接手者的三句话

1. **先读 31 条错误，再读 §8 的 6 个模式。** 这两个加起来比剩下的文档都省时间。
2. **改动后跑 `bash run.sh` 看 exit code。** 不要相信输出好看。
3. **不确定就查 `docs/TODO.md`，不要查 CHANGELOG 或别处的待办** —— 只有 TODO 是真相源。
