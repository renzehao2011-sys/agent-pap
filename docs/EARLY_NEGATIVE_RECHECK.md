# 前期负结论复查清单（H3）

> 2026-12-20。用户要求：把项目前期判负的结论逐条记进待做复查。
> 这些结论大多形成于错误集/门禁体系建立前的早期 Sprint（2026-11-22–25），
> 原始数据有的还在，但都不是当前体系下的复跑结论。
> **不能把旧结论当定论，也不能因为旧结论就永久排除方向。**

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

### R3 · ACCEPT 末尾禁令（2026-11-22/23）

- 旧结论：ACCEPT 末尾禁令 PASS 9/30，声明槽 B 25/30；未进产品。
- 证据：[`experiments/results/accept_probe.json`](../experiments/results/accept_probe.json)；
  coupon PASS 9/30、不出码 19；numeric 15/15（两个域不能混报）。
- 复查：在错误集/门禁下重跑呈现形式对照，分开报 coupon/numeric、
  字段漂移/不出码/其它，不能用总 PASS 一个数。

### R4 · v4-pro 可测性 / ACCEPT（2026-11-23）

- 旧结论：`probe_ceiling` verdict=`untestable`；ACCEPT 在 16000 预算
  推理打满、`finish=length`，步骤 0 未通过，停止。
- 证据：[`experiments/results/probe_ceiling.json`](../experiments/results/probe_ceiling.json)；
  单次样本，ACCEPT reasoning/out=16000，B 16000 下通过。
- 复查：当前模型/预算下重做可测性，先保证任务和工具不成为混杂因素；
  不能把“当前不可测”当成“方向无效”。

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

### R6 · 温度控制假设被推翻（2026-11-26）

- 旧结论：`temperature=0` 下仍然翻转，0 与 1.0 分散度无差别；
  “endpoint 不接受温度控制，不确定性在 provider 端”，于是放弃确定性、
  改重复采样。
- 证据：`docs/archive/PLAN.md` 3d 节（无单独结果 JSON）；
  g04 `[F,F,T]`、g10 `[T,F,F]`，同输入三次输出 310/302/247B。
- 复查：当前 endpoint / 模型是否仍忽略 temperature；若是，确认重复采样
  仍是唯一办法，别把旧 endpoint 行为当永久结论。

### R7 · 缓存命中率 0.93 未复现（2026-11-26）

- 旧结论：原仓库 0.93 命中率未复现；本机归因到「重复前缀 = 命中 token」，
  且缓存优化被降级/放最后。
- 证据：`docs/archive/PLAN.md`「命中率优化」；无单独结果 JSON，
  只有 `experiments/cache_probe.py` 与 0.496/0.763 的历史记录。
- 复查：当前 endpoint 下重新测同对话内趋势，区分首条必然 0% 与后续；
  不要把旧 endpoint 的 0.93 当作必须复现的指标。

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
