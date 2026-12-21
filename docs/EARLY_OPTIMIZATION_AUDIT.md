# 早期优化结论复核：输出 / Prompt(v_lean) / 工具剪枝 / R 系列

> 2026-12-22。范围是错误集与门禁体系建立前（2026-11-22–26 早期 Sprint）的
> 既有结论，以及当前默认 system 段 `v_lean`。方法：只读核对 git 历史、
> `experiments/*.py`、`experiments/results/*.json`、`pap/*.py` 与文档；
> 能补的可复现路径/守卫直接修，**不改默认 system 字节、不改 accepted 夹具**。
> 真实模型只跑了 T29 的当前 runner 对照（见 §1.3），R1/R3/R4/R6/R7 尚未重跑。

## 0. 一句话结论

| 模块 | 现有证据能支持的 | 不能支持的（旧口径要收回或降级） |
|---|---|---|
| Prompt / `v_lean` | 早期单轮实验里，去掉 ENVELOPE/TOOLS 对出码有利（n=3/变体，很小） | “686B 槽 = 3/3”、`fix_probe` 的 V2→V3 提升；当前 686B 槽体文本里的 705B/3/3 也是错记 |
| 输出优化 | 信封使输出中位 tokens 涨 33.5%（n=30/组），PASS 11/30→10/30 | “结构合规 3/3”“多轮 drift 0”无脚本/原始数据；真实 runner 上 NOTE 上限并未被协议校验 |
| 工具剪枝 | 保留 `observe/act/verify` 后删 9 个无关工具，coupon 6×5 三条件均 30/30 | “工具越少越差是单调的”“核心外智能选择有效/无效”；90-call 的 selected 恒等于 core |
| R 系列 | R1-R7 的旧数字/结论已逐条标注证据等级 | 除 R2 外没有当前体系下的新真实复跑；R6/R7 连归档原始 JSON 都缺 |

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
3. **槽体自身还带着旧数字**：`protocol/v1.yaml` 中 `v_lean` 槽正文写
   “实测产出率最高的一档（705B，3/3）”。这是 system 段实际包含的内容，
   与当前 686B 不符。改它会让字节数变化并触发快照/缓存冻结变更，本轮
   **只记录不改**，需要单独变更评审（见 §4）。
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
结果写入 `experiments/results/v_lean_runner_review.json`：

| 条件 | system | user HINT | PASS | 调用轮次 | tokens_out 合计 | tokens_out 中位 | 备注 |
|---|---|---|---:|---:|---:|---:|---|
| `lean_hint` | v_lean 686B | 有 | **15/15** | 17 | 23038 | 1275 | 当前 T15/run_task 路径 |
| `simple_hint` | v_simple 2100B | 有 | **15/15** | 15 | 15160 | 950 | 同 HINT 下 system 差异 |
| `simple_plain` | v_simple 2100B | 无 | 6/15 | 92 | 82534 | 5548 | 9 次 E_MAX_TURNS |
| `lean_plain` | v_lean 686B | 无 | 0/15 | 30 | 27097 | 1763 | 15/15 E_UNPARSABLE |

解读（n=3 任务，简单任务天花板明显，不能外推）：

- 当前生产路径 `v_lean+HINT` 在这批任务上 15/15，**没有复现“v_lean 会导致
  E_UNPARSABLE”的担忧**；但 `v_lean` 不带 HINT 时 15/15 都是 E_UNPARSABLE，
  说明格式可用的关键在调用方的 HINT，不在 v_lean 精简本身。
- 同样带 HINT 时，`v_simple` 也 15/15，token 还更低（中位 950 vs 1275）。
  因此这批数据既不支持“v_lean 明显更好”，也不支持“v_simple 全面更差”；
  旧“完整协议 system 一定压产出”的结论，在 runner+HINT 路径上没有复现，
  不能拿单轮 `fix_probe` 的结果外推到当前执行器。
- `simple_plain` 6/15、平均 6.1 轮、9 次 E_MAX_TURNS：同样是 v_simple 槽，
  差别只在有没有 user 末尾 HINT。这不是“v_simple 能力差”，而是当前 runner
  的提示位置/协议要求让模型在没有 HINT 时偏离格式与任务；与既有
  `fmt_placement` 的结论方向一致。
- 默认槽保持 `v_lean` 的合理理由是“当前生产路径已验证可用”，不是
  “705B/686B 3/3 优于 v_simple”。在获得更大/更难任务上的对照前，不把
  `simple_hint` 的 token 优势当作换槽依据（样本小、无难度区分）。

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

- `run_task.HINT` 要求“代码块放在 NOTE 之后”，而 `split_zones()` 会把 NOTE
  之后的所有行归进 NOTE；`runner` 只用 `E.parse()` 判格式，不走 `E.check()`，
  所以模型实际输出的 NOTE 可以超 120 字。协议、HINT、runner 三者的“NOTE 封顶”
  口径不一致，属于需要单独决策的协议问题（不能只在一个模块里改）。
- `output_ab.py` 的 B 条件没测结构合规；R1 若要重跑，应改为对输出跑
  `E.parse/check` 并统计 E_UNPARSABLE、NOTE 长度与多轮 drift。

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
| R1 | `output_ab.json` A/B 各 n=30；单轮、模板在 user | 只支持 token 成本与 PASS；结构合规/多轮 drift 无证据；README 已改 | 记录；待按当前 runner 预注册复跑 |
| R2 | `tool_prune.json` 60 行；`tool_prune_recheck.json` 90 行 | 旧负结果混杂能力边界；selected≡core，核心外选择未测 | 文档/注释修正；见 §3 |
| R3 | `accept_probe.json` rows=45：coupon 9/30、不出码 19；numeric 15/15 | 数据完整；与 `granularity.json` 的 B 基线 25/30 是不同文件 | 脚本输出路径改到 `experiments/results/` |
| R4 | `probe_ceiling.json`：B stop/PASS，ACCEPT length/FAIL；n=1/条件 | 只能当旧 endpoint 可测性探针；不能推方向无效 | 脚本输出路径改到 results；未复跑 |
| R5 | `ablation` n=6/格、`fix_probe` n=3/变体、`crossdomain` n=6/槽 | 见 §1：V2=V3、686B 未测、槽体文本旧数字 | 文档/注释修正；已预注册 runner 对照 |
| R6 | 无独立 JSON；`docs/archive/PLAN.md` 3d | 旧 endpoint 结论未在新 endpoint 复验；`llm.py` 注释与默认 temp=0 冲突 | 修正注释；未复跑 |
| R7 | `cache_probe.py` 原先只打印；无 0.658/0.674/0.834 原始档 | “所有槽贴天花板”只覆盖 v_project/v_rich；v_lean 结构性零命中 | 加结果落盘 `experiments/results/cache_probe.json`；未复跑 |

其他证据路径问题：`granularity.py`、`grain_e.py`、`grain_pro.py`、
`attribution.py`、`probe_death.py` 原来也写仓库根（与 `experiments/results/`
里的归档不一致），已统一改到 results；`claims_audit.py`/`concurrency_check.py`
仍写根目录，属门禁/其他审计范围，本轮未动。

---

## 5. 本轮改动清单

- `pap/envelope.py`：报告四键回填、四段齐全校验、分区顺序校验；`tests/test_envelope_report.py` +3。
- `README.md` / `README.en.md`：Prompt、输出、工具剪枝三节去掉无证据/错误口径；
  设计取舍表同步。
- `docs/PARAM_DECISION_FUNCTIONS.md` / `docs/HANDOFF.md` / `docs/OPTIMIZATION_ROADMAP.md`
  / `docs/TODO.md` / `docs/TWO_LINES.md`：旧数字与旧结论标注/修正。
- `docs/EARLY_NEGATIVE_RECHECK.md`：R1–R7 逐条“审查”注记。
- `pap/build_system.py` / `pap/select_tools.py` / `pap/llm.py` / `tests/test_lean_slot.py`
  / `protocol/v1.yaml` 注释：对齐真实证据（**system 输出字节未变**）。
- `experiments/*`：R3/R4/granularity/grain/attribution/probe_death 结果路径统一到
  `experiments/results/`；`cache_probe.py` 增加原始读数落盘。
- 新增 `experiments/v_lean_runner_review.py`、`experiments/results/v_lean_runner_review.json`（§1.3，60 runs）。
- error-dataset 登记 ERR-050（fix_probe 同条件/686B 未测）、ERR-051（输出结论无原始数据）、ERR-052（envelope 报告缺口）、ERR-053（README 测试数误改）。
- 测试数：T30 初版的 492 是误记（当时实际 490，`test_lint_counts` 会红）；本轮补 3 条 envelope 测试后实际 493，README/TWO_LINES/TODO 已对齐，`lint_counts` 通过。

## 6. 未解决 / 需要决定

1. **`v_lean` 槽体文本**仍写“705B，3/3”。改它要改 system 字节、
   `tests/test_system_sections.py` 的 686、快照文件与缓存前缀；本轮按
   “不改默认 system”保留，建议在单独变更评审中删除这句旧测量、改写为
   “证据覆盖范围”的中性陈述。
2. **HINT / NOTE 口径**：runner 的 `HINT` 与 `E.check()` 对“NOTE 后代码块”的
   处理不一致，真实模型输出可绕过 NOTE 120 字限制；需要协议层决定。
3. **R1/R3/R4/R6/R7 的真实模型复跑**：本机有 `deepseek-flash` 配置，但本轮
   只完成 T29 的 v_lean runner 对照；其余 R 项仍缺预注册实验和当前门禁下的数据。
   特别地，R5 本轮对照表明“user HINT”是一个强混杂因素，之后比较 system
   槽位时必须固定/报告 HINT 条件。
4. **核心外工具选择**：仍缺会触发非核心工具的任务/工具集，不能把 selected=core
   的 30/30 外推为智能剪枝。

## 7. 复跑命令

```bash
cd /root/workspace/agent-pap
python3 -m pytest tests -q
bash run.sh
python3 experiments/v_lean_runner_review.py   # 真模型，会消耗预算
```
