# 前期负结论复查清单（H3）

> 2026-12-20。用户要求：把项目前期判负的结论逐条记进待做复查。
> 这些结论大多形成于错误集/门禁体系建立前的早期 Sprint（2026-11-22–25），
> 原始数据有的还在，但都不是当前体系下的复跑结论。
> **不能把旧结论当定论，也不能因为旧结论就永久排除方向。**
>
> 2026-12-22 复核（输出/prompt/工具剪枝/R 系列）见
> [`EARLY_OPTIMIZATION_AUDIT.md`](./EARLY_OPTIMIZATION_AUDIT.md)；下面每条的“审查”是
> 对现有脚本/JSON 的复核，不是新跑模型实验（R5 的 runner 对照另记）。

## 1. 复查口径

- “前期”指早期 Sprint 的实验，不等同于当前 475 测试 / 19 道门禁体系；
- 每条都要先在**当前错误集与门禁**下复跑，跑前预注册判据；
- 不允许用旧 JSON 直接宣布“仍成立/不成立”；
- 实验需要真模型调用和预算，**H3 先作为待办，不立即执行**；
- 参考仓库和用户补充资料齐了再排实验顺序。

## 2. 逐条清单（R1–R7）

### R1 · 输出信封 / NOTE 封顶省 token（2026-11-24）

- 旧结论：输出信封让 `tokens_out` 中位数比裸输出涨 33.5%
  （2987 → 3988），PASS 11/30 → 10/30；“NOTE 封顶省输出”作废。
- 证据：[`experiments/results/output_ab.json`](../experiments/results/output_ab.json)，
  A/B 各 n=30；A ≈ 2987 / 11 pass，B ≈ 3988 / 10 pass。
- 复查：在当前错误集/门禁下区分“输出结构收益”与“token 成本”，
  测封顶是否真的省；不能只拿中位数和单批 PASS 下结论。
- **审查（2026-12-22）**：归档 `output_ab.json` 只支持“tokens 中位 +33.5%、
  PASS 11/30→10/30”。README 曾写的“结构合规 3/3 / 多轮 drift 0”在仓内找不到
  脚本或原始数据；`output_ab.py` 的 B 只是单轮把模板拼在 user 后，没有经过
  `envelope.check()`，也没有多轮。
- **2026-12-22 复跑**（[r1_output_recheck.json](../experiments/results/r1_output_recheck.json)）：
  A/B tokens_out 中位 1544/1676（+8.6%）、PASS 13/30 vs 14/30；B 的 parse/check
  28/30、NOTE 最大 60；旧“+33.5%”未复现。
- **2026-12-22 R1b 多轮 drift**（[r1b_multiturn_drift.json](../experiments/results/r1b_multiturn_drift.json)）：
  ladder_l2/l3 各 5 次、31 次模型调用，check 31/31、intent drift 0/31、任务 10/10；
  这给了“drift 0”当前样本下的实测依据。预检曾因 v_lean+HINT 缺 META 模板全部
  check 失败（ERR-055，见 `r1b_multiturn_drift_precheck.json`），已修并重跑。

### R2 · 工具列表剪枝 / select_tools（2026-11-25）

- 旧结论：工具集剪枝“已判负”，12 工具 30/30 → 1 工具 26/30，策略关闭。
- 证据：[`experiments/results/tool_prune.json`](../experiments/results/tool_prune.json)，
  6 任务 × 5 次；但 `picked == ["act"]`，实际把 observe/verify 也砍掉。
- 复查：它测的是“砍能力边界”，没有测“保留必要能力的智能选择”；
  详见 [`TOOL_PRUNING_RECHECK.md`](./TOOL_PRUNING_RECHECK.md)。这是五项里
  最需要重做实验设计的一条。
- 2026-12-21 自查结果：90 calls（6 任务 × 5 次 × full/core/selected），三条件均
  30/30；selected 在 coupon 任务上等于 core（核心外工具未被触发）。旧负结果
  主要混杂能力边界被砍；核心外智能选择仍无有效样本，不能提前当结论。
- **审查（2026-12-22）**：旧归档只有 full / selected 两条件，`selected` 实际是
  `["act"]`（把 observe/verify 也砍了）；README 中间两行无原始 JSON/脚本。
  90-call 复核的 `selected` 恒等于 core，不能用来证明核心外智能选择。
- **2026-12-22 R2-ext**（[tool_prune_core_external_recheck.json](../experiments/results/tool_prune_core_external_recheck.json)）：
  3 个任务附加非核心触发词后 selected 真的 != core（sql_query/notify/git_commit）；
  full 14/15、core 15/15、selected 13/15（n=15/条件）。文本工具表下仍无收益证据，
  不是真实 tool-call harness。

### R3 · ACCEPT 末尾禁令（2026-11-22/23）

- 旧结论：ACCEPT 末尾禁令 PASS 9/30，声明槽 B 25/30；未进产品。
- 证据：[`experiments/results/accept_probe.json`](../experiments/results/accept_probe.json)；
  coupon PASS 9/30、不出码 19；numeric 15/15（两个域不能混报）。
- 复查：在错误集/门禁下重跑呈现形式对照，分开报 coupon/numeric、
  字段漂移/不出码/其它，不能用总 PASS 一个数。
- **审查（2026-12-22）**：`accept_probe.json` rows=45：coupon 9/30、不出码 19、
  numeric 15/15；与 `granularity.json` 的 B 基线 25/30（独立文件）同批可比性
  需在复跑时确认。脚本原写仓库根，已改到 `experiments/results/`。
- **2026-12-22 复跑**（[accept_recheck.json](../experiments/results/accept_recheck.json)）：
  B 与 ACCEPT 均为 coupon 28/30、numeric 15/15、字段漂移 0；旧
  “ACCEPT 9/30 vs B 25/30”未复现，不能再用旧数字作当前证据。

### R4 · v4-pro 可测性 / ACCEPT（2026-11-23）

- 旧结论：`probe_ceiling` verdict=`untestable`；ACCEPT 在 16000 预算
  推理打满、`finish=length`，步骤 0 未通过，停止。
- 证据：[`experiments/results/probe_ceiling.json`](../experiments/results/probe_ceiling.json)；
  单次样本，ACCEPT reasoning/out=16000，B 16000 下通过。
- 复查：当前模型/预算下重做可测性，先保证任务和工具不成为混杂因素；
  不能把“当前不可测”当成“方向无效”。
- **审查（2026-12-22）**：归档只有 n=1/条件（B stop/PASS，ACCEPT length/FAIL，
  reasoning=out=16000）；脚本原写仓库根，已改到 `experiments/results/`。
- **2026-12-22 复跑**（[probe_ceiling_recheck.json](../experiments/results/probe_ceiling_recheck.json)）：
  B/ACCEPT 都 finish=stop、PASS（reasoning 12270/12011，out 12394/12314）；
  verdict=testable，旧 untestable 未复现（当前 endpoint/模型下）。

### R5 · 协议 system / ENVELOPE / TOOLS 段负贡献（2026-11-22–26）

> 用户 2026-12-21 对当前 `v_lean` 槽有疑点；先记录，待与 R5、
> build_system 输出和真实调用一起复查，暂不改默认。

- 旧结论：完整协议 system 0/6、裸 system 6/6；去掉 ENVELOPE/TOOLS 后
  逐步升到 3/3，默认槽定为 `v_lean`（686B）。
- 证据：[`experiments/results/ablation.json`](../experiments/results/ablation.json)
  （S1U0 0/6、S1U1 1/6、裸 6/6）、
  [`crossdomain.json`](../experiments/results/crossdomain.json)（v_lean 2/6 vs v_simple 0/6）、
  [`fix_probe.json`](../experiments/results/fix_probe.json)（V0 0/3 → V3 3/3）。
- 复查：这不是“已判死”的结论，而是当前 `v_lean` 的早期依据；在
  当前错误集/门禁下复看 system 段切除是否仍成立，注意任务、格式、
  模型和样本量混杂。
- **审查（2026-12-22）**：`fix_probe.py` 的 V2 与 V3 都是 705B 的同一条件
  （v_simple 无 CONTEXT PACK），2/3 与 3/3 的差异只能来自模型波动；当前
  686B `v_lean` 不在该批条件里（那批用的是 v_simple 的槽体）。槽文本的
  “705B，3/3”已于 2026-12-22 第二轮等字节替换（仍 686B），快照已重建。
- **2026-12-22 当前 runner 对照**（[v_lean_runner_review.json](../experiments/results/v_lean_runner_review.json)）：
  v_lean+HINT 15/15、v_simple+HINT 15/15、v_simple 无 HINT 5/15、v_lean 无 HINT
  0/15；HINT 是强混杂因素，不能把单轮结论外推到 runner。（HINT 补 META 模板后
  的重跑结果；修复前 precheck 见 ERR-055。）

### R6 · 温度控制假设被推翻（2026-11-26）

- 旧结论：`temperature=0` 下仍然翻转，0 与 1.0 分散度无差别；
  “endpoint 不接受温度控制，不确定性在 provider 端”，于是放弃确定性、
  改重复采样。
- 证据：`docs/archive/PLAN.md` 3d 节（无单独结果 JSON）；
  g04 `[F,F,T]`、g10 `[T,F,F]`，同输入三次输出 310/302/247B。
- 复查：当前 endpoint / 模型是否仍忽略 temperature；若是，确认重复采样
  仍是唯一办法，别把旧 endpoint 行为当永久结论。
- **审查（2026-12-22）**：无独立结果 JSON；`llm.py` 当前仍发
  `temperature=0`，注释却写“让测试确定”，与旧结论“端点忽略温度”冲突。
- **2026-12-22 复跑**（[temperature_recheck.json](../experiments/results/temperature_recheck.json)）：
  温度 0.0/1.0 各 3 任务 ×3 次，所有 9 组都是 3/3 不同输出（temp=0 也一样）；
  旧“t=0 仍翻转、重复采样”的现象仍成立；不能据此断言端点机制。

### R7 · 缓存命中率 0.93 未复现（2026-11-26）

- 旧结论：原仓库 0.93 命中率未复现；本机归因到「重复前缀 = 命中 token」，
  且缓存优化被降级/放最后。
- 证据：`docs/archive/PLAN.md`「命中率优化」；无单独结果 JSON，
  只有 `experiments/cache_probe.py` 与 0.496/0.763 的历史记录。
- 复查：当前 endpoint 下重新测同对话内趋势，区分首条必然 0% 与后续；
  不要把旧 endpoint 的 0.93 当作必须复现的指标。
- **审查（2026-12-22）**：`cache_probe.py` 只打印、不落 JSON，0.658/0.674/0.834
  在仓内没有可追溯原始档；README “所有槽贴天花板”只覆盖 v_project/v_rich，
  v_lean 686B 低于两块，是结构性零命中。
- **2026-12-22 复跑**（[cache_recheck.json](../experiments/results/cache_recheck.json)）：
  18 跳；v_lean hit 恒 0；v_project 后续 hit=384、总命中率 0.522；v_rich
  hit=896、总命中率 0.723；与旧 PLAN 的总率一致，旧 0.93 仍未复现。

## 3. 已撤销/已被证明是实验装置的，不列入复查

- `3 步任务 0/3，B 层被证伪`：后来定位为信封/格式/通道问题，不是模型能力结论；
- 第一次 `L1 0/6`：conftest 缺失 + 三个通道 bug，修后 6/6；
- `demo 0/2`：后来定位为格式指令位置/任务歧义，修后 5/5。

这些旧结论保留在归档里，但不要再作为“负结果”引用。

另外两类不算本清单：

- `T8b` 用 n=2 判 `MAX_BAD_RETRY` 无效：已在 D17 的重测轨道里，不再重复立 H3；
- `D18 c4_retention` 的 `no_such_param`：属较后期且带 HTTP `precheck()`
  证据，不是“早期 AI 自述”的负结论。

## 4. 排期

- 先补参考仓库与预注册判据；
- 优先顺序建议：R2（实验设计最有问题）→ R1 → R5 → R3 → R4 → R6 → R7；
- 每项至少记录：n、模型、预算、门禁结果、PASS、token、失败分类；
- 结果无论正负，都按当前门禁体系归档，不直接改 `v_lean` 等已冻结默认值。
