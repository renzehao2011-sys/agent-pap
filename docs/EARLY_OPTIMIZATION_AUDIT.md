# 早期优化结论复核：输出 / Prompt(v_lean) / 工具剪枝 / R 系列

> 2026-12-22。范围是错误集与门禁体系建立前（2026-11-22–26 早期 Sprint）的
> 既有结论，以及当前默认 system 段 `v_lean`。方法：只读核对 git 历史、
> `experiments/*.py`、`experiments/results/*.json`、`pap/*.py` 与文档；
> 能补的可复现路径/守卫直接修，**不改默认 system 字节、不改 accepted 夹具**。
> 真实模型跑了 T29 的当前 runner 对照（§1.3）以及 R1/R3/R4/R6/R7 复跑（`R_SERIES_RECHECK.md`）。

## 0. 一句话结论

| 模块 | 现有证据能支持的 | 不能支持的（旧口径要收回或降级） |
|---|---|---|
| Prompt / `v_lean` | 早期单轮实验里，去掉 ENVELOPE/TOOLS 对出码有利（n=3/变体，很小） | “686B 槽 = 3/3”、`fix_probe` 的 V2→V3 提升；槽体文本曾把 705B/3/3 当实测（已等字节修正） |
| 输出优化 | 信封使输出中位 tokens 涨 33.5%（n=30/组），PASS 11/30→10/30 | “结构合规 3/3”“多轮 drift 0”无脚本/原始数据；真实 runner 上 NOTE 上限并未被协议校验 |
| 工具剪枝 | 保留 `observe/act/verify` 后删 9 个无关工具，coupon 6×5 三条件均 30/30 | “工具越少越差是单调的”“核心外智能选择有效/无效”；90-call 的 selected 恒等于 core |
| R 系列 | R1–R7 已逐条复核并有新结果：R1 旧 +33.5% 未复现、R1b 多轮 drift 0/31；R2-ext 触发核心外工具后无收益证据；R3 ACCEPT 旧 9/30 未复现；R4 当前 testable；R6 temp=0 仍不确定；R7 缓存命中序列复现 | 复跑 n 小；R2-ext 仍非真实 tool-call harness；旧 endpoint/旧模型结论不能永久化 |

---

## 1. Prompt 优化 / `system` 段 / `v_lean`

### 1.1 旧证据的真实口径

| 实验（n） | 原始结果 | 说明 |
|---|---|---|
| `ablation.json`（4 格 ×6） | S0U0 6/6、S0U1 6/6、S1U0 0/6、S1U1 1/6 | system 是主因；user 结构无损 |
| `fix_probe.json`（4 变体 ×3） | V0 0/3、V1 1/3、V2 2/3、V3 3/3 | V2 与 V3 **都是 705B 且字节相同**；V3 用的是 `v_simple` 的控制律+槽 |
| `crossdomain.json`（2 槽 ×6） | `v_lean` 2/6（出码 3/6）、`v_simple` 0/6 | 单轮 coupon 域，每任务仅 1 次；不含 runner/HINT |

### 1.2 发现

1. **`fix_probe` 的最后一级不是独立条件**：`V2 去掉 ENVELOPE+TOOLS` 与
   `V3 只留 CONTROL LAW+SLOT` 的差异只有 `CONTEXT PACK`，而 `v_simple`
   根本没有 context pack，所以两段文本逐字节相同。2/3 与 3/3 的差别只能
   来自模型波动。旧文写下的“2100→1064→705→686”链条把 V2/V3 当成两个
   递进条件，造成了假剂量关系。
2. **当前 686B `v_lean` 不在 R5 条件里**：`fix_probe` 的 705B 是 `v_simple`
   的控制律+槽。686B 的 `v_lean` 槽体文本不同；`crossdomain` 是唯一直接
   用了当前 686B 的归档（2/6，单次）。所以旧文里的“686B 3/3”没有对应测量。
3. **槽体自身还带着旧数字**：`protocol/v1.yaml` 中 `v_lean` 槽正文原写
   “实测产出率最高的一档（705B，3/3）”。2026-12-22 第二轮已用**等字节**的
   中文表述替换为“单轮对照支持精简； 信封由调用方补，代价是每轮少一份结构化
   收尾。”，v_lean 仍为 686B；快照已重建、已有测试仍通过。
4. **文档口径多处漂移**：`PARAM_DECISION_FUNCTIONS.md` 还把 `v_lean` 写成
   294B；`HANDOFF.md` 写“2100B→686B，2/3→3/3”和“v_lean 已到 0.674/0.667”
   （0.674 是 `v_project` 的历史读数）。已改。
5. **runner 真实路径依赖外部 HINT**：`run_task.py` 与 T15 executor 都在
   user 末尾拼 `HINT`，`v_lean` 本体不含 ENVELOPE；单轮裸调用不能代表它。
   本轮补了当前 `runner.drive` + `run_task.HINT` 的预注册对照（§1.3）。

### 1.3 本轮真实 runner 对照（T29）

预注册见 `experiments/v_lean_runner_review.py` 文件头：3 个数值工具任务 ×
每条件 5 次；模型 `deepseek-flash`，预算 5000，最多 6 轮，`ab._call` 温度 0；
四条件 `lean_hint` / `simple_hint` / `simple_plain` / `lean_plain`。
结果写入 `experiments/results/v_lean_runner_review.json`（HINT 补 META 模板后重跑；
修复前结果保留为 `v_lean_runner_review_precheck.json`）：

| 条件 | system | user HINT | PASS | 调用轮次 | tokens_out 合计 | tokens_out 中位 | 备注 |
|---|---|---|---:|---:|---:|---:|---|
| `lean_hint` | v_lean 686B | 有 | **15/15** | 19 | 18761 | 1092 | 当前 T15/run_task 路径 |
| `simple_hint` | v_simple 2100B | 有 | **15/15** | 15 | 12348 | 884 | 同 HINT 下 system 差异 |
| `simple_plain` | v_simple 2100B | 无 | 5/15 | 98 | 82312 | 5888 | 10 次 E_MAX_TURNS |
| `lean_plain` | v_lean 686B | 无 | 0/15 | 30 | 25482 | 1592 | 15/15 E_UNPARSABLE |

解读（n=3 任务，简单任务天花板明显，不能外推）：

- 当前生产路径 `v_lean+HINT` 在这批任务上 15/15，**没有复现“v_lean 会导致
  E_UNPARSABLE”的担忧**；但 `v_lean` 不带 HINT 时 15/15 都是 E_UNPARSABLE，
  说明格式可用的关键在调用方的 HINT，不在 v_lean 精简本身。
- 同样带 HINT 时，`v_simple` 也 15/15，token 还更低（中位 884 vs 1092）。
  因此这批数据既不支持“v_lean 明显更好”，也不支持“v_simple 全面更差”；
  旧“完整协议 system 一定压产出”的结论，在 runner+HINT 路径上没有复现，
  不能拿单轮 `fix_probe` 的结果外推到当前执行器。
- `simple_plain` 5/15、98 次调用、10 次 E_MAX_TURNS：同样是 v_simple 槽，
  差别只在有没有 user 末尾 HINT。这不是“v_simple 能力差”，而是当前 runner
  的提示位置/协议要求让模型在没有 HINT 时偏离格式与任务；与既有
  `fmt_placement` 的结论方向一致。
- 默认槽保持 `v_lean` 的合理理由是“当前生产路径已验证可用”，不是
  “705B/686B 3/3 优于 v_simple”。在获得更大/更难任务上的对照前，不把
  `simple_hint` 的 token 优势当作换槽依据（样本小、无难度区分）。
- 首次预检（`v_lean_runner_review_precheck.json`）用的是没有 META 模板的旧 HINT，
  lean_hint/simple_hint 虽报 15/15 但只是 parse 放行、check 未过；按 ERR-055 修好
  HINT 后重跑，同样的 15/15 才是 parse+check 都通过的结果。

---

## 2. 输出优化

### 2.1 证据

`output_ab.json`（6 任务 ×5 次，A/B 各 n=30，单轮、`ab._call`）：

| 条件 | tokens_out 中位 | PASS | 结构合规 | 多轮 drift |
|---|---:|---:|---|---|
| A 裸输出 | 2987 | 11/30 | 未测 | 未测 |
| B 用户侧附信封模板 | 3988 | 10/30 | 未测 | 未测 |

只支持“变长 +33.5%、PASS 约降 1/30”。README 原表的“结构合规 3/3 /
多轮 drift 0”在仓库内找不到对应脚本或结果文件；`output_ab.py` 的 B 条件
只是把模板拼在 user 后，没有走 `E.parse/check`，也不是多轮。已改 README。

### 2.2 实现缺口（已修/记录）
本轮在 `pap/envelope.py` 找到并修了三处，均有回归测试：

- `E.parse()` 原先丢弃 `scope/function/boundary/cost` 四键（`Envelope` 有字段
  但解析不回填），报告只写得出、读不回。已回填。
- `E.emit()`/`E.check()` 原先不执行“四段齐全”的协议要求，只写一段也放行；
  已接入 `check_report()`。
- `E.check()` 原先不校验分区顺序；乱序 `NOTE/META/DELTA` 也通过。已拒绝。

仍记录、未修的设计缺口：

- 已修（2026-12-22 第二轮）：`split_zones()` 现在把 NOTE 之后的 Markdown 代码
  围栏当作信封外附录，不再并进 NOTE；`run_task.HINT` / `pipeline` 的格式提示
  明确“代码块不算 NOTE 内容；NOTE 不超过 120 字”；`runner.invalid_envelope`
  在 `E.parse` 后调用 `E.check`（保留 E_EMPTY_OK 优先级），所以真实模型输出的
  NOTE 上限、分区顺序、报告四段齐全都会被校验。补 2 条回归测试。
- `output_ab.py` 的 B 条件没测结构合规；R1 已另写 `r1_output_recheck.py`
  对输出跑 `E.parse/check` 并统计 NOTE 长度。

---

## 3. 工具剪枝

旧 `tool_prune.json` 只存了两个条件：

- 全量 12 工具：30/30；
- 选中：`picked == ["act"]`，26/30（只留 1 个，连 `observe`/`verify` 也砍了）。

README 原有的 `act+verify 29/30`、`act+observe 27/30` 没有原始 JSON/脚本，
不能当独立证据，也不能据两条件写“单调变差”。

2026-12-21 的 90-call 复核（6 任务 ×5 次 × full/core/selected）：
full 30/30、core 30/30、selected 30/30；但 selected 在 6 个任务上全部等于 core，
`select_tools` 的核心外触发工具从未被选中。因此它能说明“保留核心能力后删无关
工具不掉 PASS”，不能说明“核心外智能工具选择有效/无效”。

本轮修正：

- README/README.en 的四档表与“单调”结论改为两条件事实；
- `docs/OPTIMIZATION_ROADMAP.md`、`docs/PARAM_DECISION_FUNCTIONS.md` 同步；
- `pap/select_tools.py` 的 docstring 不再把旧结果当“裁得越狠越差”的实测答案；
- 默认 `select_tools` 仍为 `limit=None`（只排序不裁剪），生产零调用未变。
- 仍待做：设计含非核心工具触发词的 coupon 语料，才能回答“核心外选择”。

---

## 4. R 系列逐条审查

| # | 现有证据 | 审查结论 | 本轮动作 |
|---|---|---|---|
| R1 | `output_ab.json` n=30；新 `r1_output_recheck.json` n=30；`r1b_multiturn_drift.json` 31 calls | 旧 +33.5% 未复现（新 +8.6%）；B parse/check 28/30、NOTE max 60；多轮 intent drift 0/31、check 31/31 | 已复跑并改 README/清单 |
| R2 | `tool_prune.json` 60 行；`tool_prune_recheck.json` 90 行；新 `tool_prune_core_external_recheck.json` 45 calls | 旧负结果混杂能力边界；selected≡core；R2-ext 让 selected 真的含非核心工具，full/core/selected=14/15、15/15、13/15（文本工具表） | 文档/注释修正；补测触发任务 |
| R3 | `accept_probe.json` rows=45；新 `accept_recheck.json` rows=90 | 当前 B 与 ACCEPT 均 coupon 28/30、numeric 15/15；旧 9/30 vs 25/30 未复现 | 脚本路径修正；已复跑 |
| R4 | 新 `probe_ceiling_recheck.json`：B/ACCEPT 均 stop/PASS；n=1/条件 | 当前 endpoint 下 verdict=testable，旧 untestable 未复现 | 脚本路径修正；已复跑 |
| R5 | `ablation` n=6/格、`fix_probe` n=3/变体、`crossdomain` n=6/槽 | 见 §1：V2=V3、686B 未测、槽体文本旧数字 | 文档/注释修正；已预注册 runner 对照 |
| R6 | 新 `temperature_recheck.json` 18 calls | temp 0/1 下同输入 3 次都 3/3 不同输出；temp=0 仍不确定 | 注释修正；已复跑 |
| R7 | 新 `cache_recheck.json` 18 跳 + system 探针 | v_lean hit 0；v_project/v_rich 后续 hit 384/896；旧 0.674/0.834 与旧 0.93 结论见 8 轮 | 脚本落盘；已复跑 |

其他证据路径问题：`granularity.py`、`grain_e.py`、`grain_pro.py`、
`attribution.py`、`probe_death.py` 原来也写仓库根（与 `experiments/results/`
里的归档不一致），已统一改到 results；`claims_audit.py`/`concurrency_check.py`
仍写根目录，属门禁/其他审计范围，本轮未动。

---

## 5. 本轮改动清单

- `pap/envelope.py`：报告四键回填、四段齐全校验、分区顺序校验、NOTE 后代码块
  归为信封外附录；`pap/runner.py` 接入 `E.check`；`tests/test_envelope_report.py` +3、
  `tests/test_envelope.py` +2。
- `README.md` / `README.en.md`：Prompt、输出、工具剪枝三节去掉无证据/错误口径；
  设计取舍表同步。
- `docs/PARAM_DECISION_FUNCTIONS.md` / `docs/HANDOFF.md` / `docs/OPTIMIZATION_ROADMAP.md`
  / `docs/TODO.md` / `docs/TWO_LINES.md`：旧数字与旧结论标注/修正。
- `docs/EARLY_NEGATIVE_RECHECK.md`：R1–R7 逐条“审查”注记。
- `protocol/v1.yaml` 的 `v_lean` 槽正文：等字节去掉旧“705B，3/3”；
  `snapshots/system_sha256.json` 已重建；`pap/build_system.py` / `pap/select_tools.py`
  / `pap/llm.py` / `tests/test_lean_slot.py` 对齐真实证据。
- `experiments/*`：R3/R4/granularity/grain/attribution/probe_death 结果路径统一到
  `experiments/results/`；`cache_probe.py` 增加原始读数落盘。
- 新增 `experiments/v_lean_runner_review.py`、`experiments/results/v_lean_runner_review.json`（§1.3，60 runs）。
- error-dataset 登记 ERR-050（fix_probe 同条件/686B 未测）、ERR-051（输出结论无原始数据）、ERR-052（envelope 报告缺口）、ERR-053（README 测试数误改）、ERR-054（NOTE/HINT 协议）、ERR-055（v_lean+HINT 缺 META 模板）。
- 测试数：T30 初版的 492 是误记（当时实际 490，`test_lint_counts` 会红）；本轮先后补 3 条 envelope 报告测试 +2 条 NOTE/代码块测试后实际 496，README/TWO_LINES/TODO 已对齐，`lint_counts`/`run.sh` 通过。
- 第二轮新增 R1/R3/R4/R6/R7 预注册脚本与 `experiments/results/*_recheck.json`（结果见 `docs/R_SERIES_RECHECK.md`）。
- 第三轮新增 R1b 多轮 drift、R2-ext 核心外工具选择的预注册与结果；另发现并修 v_lean+HINT 缺 META 模板（ERR-055），`run_task.HINT` 现在嵌入完整 literal_template。

## 6. 未解决 / 需要决定

1. **复跑样本仍小**：R1b 多轮 drift 0/31 只覆盖 2 任务 ×5；R3 是一轮重跑；
   R4 n=1/条件；R6 每格 n=3；R7 每槽 6 跳。结论只能按各自 n 使用，不能当永久机制。
2. **核心外工具选择**：R2-ext 已让 selected 真的包含非核心工具（sql_query/
   notify/git_commit），但文本工具表范式下没有收益证据，仍不是真实 tool-call
   harness；不能把 full/core/selected 14/15、15/15、13/15 外推成工具选择结论。
3. **HINT 是强混杂因素**：R5 的 runner 对照显示比较 system 槽位必须固定/报告
   HINT 条件；且 v_lean+HINT 的 HINT 必须自带 META 七行模板（ERR-055）。

## 7. 复跑命令

```bash
cd /root/workspace/agent-pap
python3 -m pytest tests -q
bash run.sh
python3 experiments/v_lean_runner_review.py   # 真模型，会消耗预算
```
