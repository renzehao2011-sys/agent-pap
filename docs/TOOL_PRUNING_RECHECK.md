# 工具剪枝负结果复核（待考究）

> 2026-12-20。用户指出：早期「工具剪枝已证伪」是错误集/门禁体系建立前的
> AI 自述，不能直接当定论。这里核对原始证据，并记录复现时要改什么。

## 1. 先给结论

**不能再说“已证伪”，只能叫“早期单次实验的负结果，待复核”。**

原始实验不是完全没落盘：`experiments/results/tool_prune.json` 存在，包含
6 个任务 × 5 次的 60 行记录；全量 12 工具 30/30，选中工具 26/30。
但它是早期 Sprint 2a 的单次实验，**没有在当前错误集/门禁体系下复跑**，
也没有独立复核。

**补充核对（2026-12-21）**：README 里还有 `act + verify 29/30`、
`act + observe 27/30` 两个中间条件，但仓库中找不到对应的原始 JSON 或
生成脚本；当前唯一有原始记录的是全量 vs 选中两条件。中间两行只能当早期
口头记录，不能当独立证据；R2 必须按当前三条件重跑。

## 2. 这个实验实际测了什么

看 `experiments/tool_prune.py`：

- 条件是「全量 12 个工具」对「`select_or_all(probe, TOOLS)` 选出的工具」；
- 结果文件里 `picked == ["act"]`；
- 也就是说，“选中”条件把 `observe` 和 `verify` 也一起砍掉了，不只是砍
  9 个无关工具；
- 因此它更接近「砍掉能力边界会变差」，**不是**“Shapley/NSGA-II 无法在
  保留必要能力的前提下选出相关工具”。

这只能作为“不要盲目砍能力边界”的早期警示，不能拿来否定智能工具选择。
把 `observe`/`verify` 误删，是实验设计混杂因素，不是“工具越少越差”的
充分证据。

## 3. 复现实验应怎么改

- 先用当前错误集与门禁体系，预注册判据；
- 至少比较：
  1. 全量工具；
  2. 保留 `observe`/`act`/`verify` + 删除无关工具（对照组）；
  3. 任务条件化选择（Shapley / NSGA-II / 其他排序）且保证能力边界不丢；
- 每个条件多重复、同任务同参考实现，只改工具清单，记录
  PASS / token / 延迟 / 选错工具的案例；
- 把“能力边界剪枝”和“无关工具降噪”分开报告；n 不足时不能下“有效/无效”结论；
- 先看是否真的减少无关工具，再看质量是否下降；不能再用只命中 `act` 的选择器。

## 4. 可参考的仓库（先做资料，不替代实验）

这些是检索到的补充，不是本项目结论：

- MIPROv2：<https://github.com/stanfordnlp/dspy>
- OPRO：<https://github.com/google-deepmind/opro>
- TextGrad：<https://github.com/zou-group/textgrad>
- ProTeGi：<https://github.com/microsoft/LNOps/tree/main/prompt_optimization>
- GRPO：<https://github.com/huggingface/trl>；verl 也可作分布式实现参考
  （<https://pypi.org/pypi/verl/json>）
- NSGA-II：<https://github.com/anyoptimization/pymoo>
- Shapley 工具重要性：AgentSHAP 论文
  <https://ar5iv.labs.arxiv.org/html/2512.12597>
- 工具 schema 剪枝：Tool-Prune 论文
  <https://arxiv.org/html/2612.12523>；MCPAgentBench
  <https://github.com/Brunestuder/MCPAgentBench>
- HSIC：<https://github.com/jamesyoung0623/HSIC>（偏图像检测的 HSIC
  bottleneck，只能作理论/实现参考，不能直接当 LLM 上下文方案）

用户也会补充参考仓库；等两边资料齐了，再决定是否立成正式实验任务。


## 5. 实验设计修复（2026-12-21，复核后修订）

模块与实验同时修：

- `pap/select_tools.py` 新增 `select_with_core(task, tools, limit=None)`：
  先保留 `observe`/`act`/`verify`，再追加触发器命中的其它工具；`limit` 不会
  截掉已有核心工具。核心能力边界不再只存在于实验脚本里。
- `condition_tools(task, tools)`：预注册三条件 — 全量 12、核心 3、
  任务选择（核心 + 命中工具）。
- 选择条件按**每个任务自己的文本**计算，不再用固定 probe；每行结果记录实际
  注入工具数/字节，统计是各任务的平均值。
- `main()` 现在跑三条件并分别报告 PASS/token/中位输出；仍使用真模型，当前只完成
  实验设计代码、模块函数与测试，真实复跑和结果归档尚未执行。
- 相关红线测试仍在 `tests/test_select_tools.py`：选择结果不得进 system。

下一步：按当前错误集/门禁复跑三条件，至少 n=5，分开报告能力边界与噪声；不能
再用旧 `tool_prune.json` 直接下结论。


## 6. 预注册与实际运行记录（2026-12-21）

预注册（跑前固定）：

- 模型 `deepseek-flash`；`ab.TASKS` 的 6 个 coupon 任务；每条件每任务 5 次重复；
  每次输出预算 5000；`ab._call` 温度 0；同一任务同一参考实现，只改 user 侧的
  工具清单。
- 三条件：full（12 工具）、core（observe/act/verify）、selected（按该任务文本
  经 `select_with_core` 选出的工具，核心永不丢）。
- 判据/报告：主看 selected 的 PASS 不低于 full；同时报告 core 对照、PASS 分数、
  out token 中位数、延迟、实际工具数和注入字节；若 selected 与 core 在这批
  coupon 任务上相同，必须明确说明它没有测到“核心之外的相关工具”收益。
- 结果写 `experiments/results/tool_prune_recheck.json`，不覆盖旧
  `experiments/results/tool_prune.json`；旧 README 中缺原始 JSON 的两行只作
  历史记录，不作当前证据。
- 跑前/跑后运行 agent-pap 当前测试/门禁；不修改 `v_lean` 或默认 system。

结果与分析见下方实际运行补记（2026-12-21 已跑）。

### 6.1 实际结果（2026-12-21）

运行命令：`python3 experiments/tool_prune.py`（`deepseek-flash`，`ab.TASKS` 6 个
coupon 任务 × 5 次 × 3 条件 = 90 calls，预算 5000，原始行见
`experiments/results/tool_prune_recheck.json`；旧 `tool_prune.json` 未覆盖）。

| 条件 | 工具数 | PASS | out 中位 | 调用平均延迟 |
|---|---:|---:|---:|---:|
| full | 12 | 30/30 | 632.5 | 3.1s |
| core | 3 | 30/30 | 682.0 | 4.2s |
| selected | 3 | 30/30 | 866.0 | 5.2s |

结论与边界：

- 在保留 observe/act/verify 的这批 coupon 任务上，去掉 9 个无关工具后 PASS
  没有下降（30/30 → 30/30）；旧“工具列表必须全量”的结论不能外推，旧负结果
  主要混杂了砍掉核心能力边界。
- **但 selected 在 6 个任务上全部等于 core**（任务文本只有 `act` 类触发词，
  核心外的 8 个工具从未被触发）：这次复核验证了“安全删无关工具”，**没有**
  验证“核心之外相关工具的智能选择”。要证明后者需要另一组会触发非核心工具
  的任务/工具集，不能把这 30/30 当作 Shapley/NSGA-II 的结论。
- token 中位数、延迟不是单调关系（selected 延迟反而更高，且有长尾）；这批
  样本不足以据此优化性能/成本，不能用 PASS 相同推出“剪枝省时”。
- 默认 system / `v_lean` 未改，`select_tools` 仍未接入生产；生产侧只保留
  `select_with_core` 这一安全候选实现与红线测试。门禁 `./run.sh` 跑前后均须
  全绿。


## 7. T15 任务契约（2026-12-21，针对 limit 歧义）

给 T15 的 R2 任务必须明确以下语义，验收测试按同一契约：

- 只改 `pap/select_tools.py` 与 `experiments/tool_prune.py`，不改测试和 system；
- `pap.select_tools.select_with_core(task, tools, limit=None, core=...)`：
  - 先按 `core` 顺序保留 tools 中存在的核心工具（默认 observe/act/verify），
    再追加按 task 文本 triggers 命中的其它工具；
  - **`limit` 是返回列表的总工具数上限**，不是“核心外额外工具数”；
  - 核心工具永不删；若 `limit` 小于当前核心工具数，仍返回全部核心工具
    （此时总数可超过 limit）；`limit=0` 等同只保留核心；
  - `limit=None` 不截断。
- 用例至少覆盖：`limit` 小于核心数（保留全部核心）、等于核心数、大于核心数
  （按总数截断但核心不丢）。
- `experiments/tool_prune.py` 对每个 `ab.TASKS` 用自己的任务文本计算
  full/core/selected；
  - `condition_tools(task, tools)` 返回 dict：`full`（全部工具排序）、`core`
    （核心工具）、`selected`（`select_with_core(task, tools)` 结果）；
  - `condition_block(task, key, tools=TOOLS)` 返回该条件下 `- name: desc`
    的工具说明文本；
  - `run(cond_key, label)` 每行返回 `cond/task/run/out/pass/n_tools/block_bytes/elapsed_ms`；
  - `main()` 以 full/核心3/选中(含核心) 三个标签调用 run 并写
    `experiments/results/tool_prune_recheck.json`（顶层含 model/repeats/budget/
    conditions/stat/rows）；旧 `tool_prune.json` 不动。
- 不改旧 `tool_prune.json`、不调用真实模型、不改 v_lean/默认 system。
