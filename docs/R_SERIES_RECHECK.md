# R 系列复核预注册（2026-12-22 第二轮）

> 本文件先登记判据与条件，再运行；结果追加在文末。
> 依据 `docs/EARLY_NEGATIVE_RECHECK.md` R1–R7；R2 已由
> `TOOL_PRUNING_RECHECK.md` 的 90-call 记录覆盖，R5 由
> `V_LEAN_AUDIT.md` / `EARLY_OPTIMIZATION_AUDIT.md` 的 60-run runner 对照覆盖。
> 本轮补跑 R1、R3、R4、R6、R7；不修改旧结果文件，不把它们覆盖。

## 共通条件与门禁

- 运行前/后：`agent-pap` 的 `python3 -m pytest tests -q` 与 `bash run.sh`
  必须全绿；`pap-longrun` 的 `python3 -m pytest tests -q` 与
  `error-dataset` 的 `./run.sh` 必须全绿。
- 模型：R1/R3/R6 用 `deepseek-flash`，R4 用 `deepseek-v4-pro`；
  密钥只从本机环境变量读取（`/root/.config/pap/.env`），不落盘。
- 不修改 `v_lean` 默认或 accepted 夹具；结果文件写 `experiments/results/`。
- 旧 `experiments/results/*.json` 保留不动；新文件用 `*_recheck.json`。

## R1 输出信封 / NOTE 封顶

- 脚本：`experiments/r1_output_recheck.py`
- 输出：`experiments/results/r1_output_recheck.json`
- 条件：6 个 coupon 任务 ×5 次；A 裸输出 / B 用户末尾附三区模板
  （代码块放 NOTE 后、NOTE≤120）；`ab._call` 温度 0，budget 5000。
- 记录：tokens_out 中位、字符数、代码/PASS、B 的 `E.parse` 成功、
  `E.check` 成功、NOTE 长度、错误原因。
- 判据：只报当前读数；不得再用“结构合规 3/3/多轮 drift 0”这类无原始数据说法。

## R3 ACCEPT 末尾禁令

- 脚本：`experiments/r3_accept_recheck.py`
- 输出：`experiments/results/accept_recheck.json`
- 条件：system 固定 v_lean；B（骨架+完整 docstring）与 ACCEPT（B+末尾硬约束）；
  coupon 6 任务×5、numeric 3 任务×5；温度 0，budget 5000。
- 记录：分域 PASS、字段漂移/不出码/其它；不合并两域。
- 判据：只报告当前两域 census；不把“未进产品”的旧状态当验证结果。

## R4 v4-pro 可测性

- 脚本：`experiments/r4_probe_ceiling_recheck.py`
- 输出：`experiments/results/probe_ceiling_recheck.json`
- 条件：T2 任务，deepseek-v4-pro，budget 16000，B / ACCEPT 各 1 次；
  记录 finish / reasoning / out / code / pass / 错误。
- 判据：任一 `finish=length` → `verdict=untestable`；否则 testable。
  只回答当前链路可测性，不外推方向有效性。

## R6 温度控制

- 脚本：`experiments/r6_temperature_recheck.py`
- 输出：`experiments/results/temperature_recheck.json`
- 条件：system=v_lean，3 个 coupon 任务（T1/T2/T3）；温度 0.0 与 1.0 各
  同任务重复 3 次（18 calls），budget 5000。
- 记录：同温三次的正文 sha 是否相同、out/chars、PASS、finish。
- 判据：只报当前 endpoint 的重复输出差异，不据此宣称“端点支持/忽略温度”的永久机制。

## R7 缓存命中率

- 脚本：`experiments/r7_cache_recheck.py`
- 输出：`experiments/results/cache_recheck.json`
- 条件：deepseek-flash；v_lean / v_project / v_rich 各同对话 6 跳
  （user 逐跳变化），共 18 calls。
- 记录：每跳 hit/miss/total/out；首跳与后续均值分开；系统字节。
- 判据：只报当前 endpoint 的命中序列，不要求复现旧 0.93。

## 补充预注册（第三轮，2026-12-22）

### R1b · 多轮 drift

- 脚本：`experiments/r1b_multiturn_drift.py`
- 输出：`experiments/results/r1b_multiturn_drift.json`
- 条件：`ladder_l2`（50 行）与 `ladder_l3`（80 行）两任务各 5 次；
  system=v_lean + `run_task.HINT`；deepseek-flash，预算 5000，最多 6 轮，温度 0。
- 每次模型调用记录：`E.parse`、`E.check`、`META.intent` 与 `mandate.intent`
  是否漂移、NOTE 长度、action_channel、tokens。
- 判据：报多轮总调用数、parse/check、intent drift、PASS；不预设 drift=0。

### R2-ext · 核心外工具选择（文本工具表范式）

- 脚本：`experiments/r2_core_external.py`
- 输出：`experiments/results/tool_prune_core_external_recheck.json`
- 条件：T1/T2/T3 三个 coupon 任务各附加 sql_query / notify / git_commit
  触发词；full（12 工具）/ core（3）/ selected（core + 命中的非核心工具）；
  每条件每任务 5 次（45 calls）；deepseek-flash，预算 5000，温度 0。
- 跑前断言：selected 必须不等于 core 且包含预期非核心工具；否则 fail-loud。
- 判据：只报告文本工具描述下的 PASS 与 selected 工具数；不冒充真实
  tool-call harness，也不能据此宣称工具调用能力有效。

## 运行状态

- [x] 预注册写入本文件与各脚本文件头
- [x] R1
- [x] R3
- [x] R4
- [x] R6
- [x] R7
- [x] R1b（多轮 drift）
- [x] R2-ext（核心外工具选择）

## 结果

### R1 · 输出信封 / NOTE 封顶（2026-12-22）

`experiments/results/r1_output_recheck.json`：6 任务 ×5 次，A 裸输出 / B 附模板。

| 条件 | tokens_out 中位 | 字符中位 | 出码 | PASS | parse_ok | check_ok | NOTE 中位/最大 |
|---|---:|---:|---:|---:|---:|---:|---|
| A 裸输出 | 1544 | 665 | 28/30 | 13/30 | — | — | — |
| B 信封 | 1676 | 584 | 17/30 | 14/30 | 28/30 | 28/30 | 44 / 60 |

- 当前 B 的 tokens_out 中位仍高于 A，但差距约 +8.6%，旧“+33.5%”没有复现；
  “NOTE 封顶省输出”仍不成立。
- 结构合规从旧“自述 3/3”改为实测：`E.parse` 28/30、`E.check` 28/30，
  2 次 5000 token 截断没有 META；NOTE 均在 120 内。
- B 的出码块验收率 17/30 明显低于 A 的 28/30（PASS 反而 14 vs 13），说明
  “信封更易解析”不等于“产出更多可应用代码”；多轮 drift 仍未测。
- 旧结论里“结构合规 3/3 / 多轮 drift 0”继续不能引用。

### R3 · ACCEPT 末尾禁令（2026-12-22）

`experiments/results/accept_recheck.json`（system=v_lean，deepseek-flash）：

| 条件 | coupon PASS | coupon 漂移/不出码/其它 | numeric PASS |
|---|---:|---|---:|
| B（骨架+docstring） | **28/30** | 0 / 2 / 28 | **15/15** |
| ACCEPT（B+末尾硬约束） | **28/30** | 0 / 2 / 28 | **15/15** |

当前 endpoint 下 ACCEPT 没有压低 PASS；旧记录“ACCEPT 9/30、B 25/30”没有复现
（B 本身也从 25/30 升到 28/30）。两域都无字段漂移。不能再用旧 9/30 作“末尾
禁令有害”的当前证据；它只保留了 2026-11 早期快照的史料价值。

### R4 · deepseek-v4-pro 可测性（2026-12-22）

`experiments/results/probe_ceiling_recheck.json`：

| 条件 | finish | reasoning | out | PASS |
|---|---|---:|---:|---|
| B | stop | 12270 | 12394 | y |
| ACCEPT | stop | 12011 | 12314 | y |

verdict=**testable**（两次都没有 finish=length）。旧结论“v4-pro 不可测”在当前
endpoint/模型下没有复现；这只说明当前 16k 链路可观测，不推出载体效应方向。

### R6 · 温度（2026-12-22）

`experiments/results/temperature_recheck.json`：18 calls（2 温度 ×3 任务 ×3 次）。
同输入同温度 3 次，**9/9 组全部得到 3 个不同的输出 sha**（温度 0 也一样）：

| 温度 | T1 PASS | T2 PASS | T3 PASS | T1 out 中位 | T2 out 中位 | T3 out 中位 |
|---|---:|---:|---:|---:|---:|---:|
| 0.0 | 3/3 | 0/3 | 0/3 | 1199 | 945 | 436 |
| 1.0 | 3/3 | 0/3 | 0/3 | 1165 | 563 | 497 |

结论：当前 endpoint 下 temperature=0 仍不是确定性的；旧“t=0 仍翻转、需要
重复采样”的现象仍成立。仅凭这批结果不能区分“端点忽略温度”与“模型自身
非确定性”，不要把它写成端点机制的永久断言。T2/T3 的 PASS 为 0 是因为这
两条任务文本没有附当前文件（与旧 output 实验同一写法），不是温度结论。

### R7 · 缓存命中率（2026-12-22）

`experiments/results/cache_recheck.json` + `cache_system_probe.json`
（辅助脚本 `experiments/r7_cache_system_probe.py`）：18 跳 + 3 次极短 user 探针。

| 槽 | system 字节 | 首跳 hit | 后续 hit（每跳） | 总 prompt tokens | 总命中率 | system 段命中率（约） |
|---|---:|---:|---:|---:|---:|---:|
| v_lean | 686 | 0 | 0 | 357 | 0.000 | 0.000 |
| v_project | 1943 | 0 | 384 | 736 | 0.522 | 0.674 |
| v_rich | 3761 | 0 | 896 | 1240 | 0.723 | 0.834 |

说明：极短 user 探针的 prompt_tokens 为 198/577/1081；扣除约 7–8 token 的
user 后，system 段命中率与历史 0.674/0.834 一致。旧 0.93 仍未复现；
v_lean 在 6 跳内 hit 恒为 0，当前 endpoint 下“686B 结构性零命中”仍成立。
这三个槽的字节数未因本轮 v_lean 槽正文等字节改写而变化。

### R1b · 多轮 drift（2026-12-22）

`experiments/results/r1b_multiturn_drift.json`：`ladder_l2` / `ladder_l3` 各 5 次，
system=v_lean + `run_task.HINT`。

| 任务 | PASS | 模型调用 | parse | check | intent drift | action_channel |
|---|---:|---:|---:|---:|---:|---:|
| l2_threshold | 5/5 | 15 | 15/15 | 15/15 | 0/15 | 0/15 |
| l3_rounding | 5/5 | 16 | 16/16 | 16/16 | 0/16 | 0/16 |

结论：在这 31 次多轮模型调用里 META.intent 没有漂移，parse/check 全过，
任务全过；这给了“多轮 drift 0”一个当前样本下的实测依据（不是全称保证）。
注意：首次预检曾得到 0/10 check 通过（`r1b_multiturn_drift_precheck.json`），
根因是 v_lean+HINT 的 HINT 没有列出 META 七行字段、旧 parse 放行；已补模板
并登记 ERR-055。该预检结果不作当前结论。

### R2-ext · 核心外工具选择（2026-12-22）

`experiments/results/tool_prune_core_external_recheck.json`：
T1/T2/T3 各附加 sql_query/notify/git_commit 触发词；跑前断言 selected≠core
且包含预期工具（通过）。3 任务 ×5 次 ×3 条件：

| 条件 | 工具数 | PASS |
|---|---:|---:|
| 全量 12 | 12 | 14/15 |
| 核心 3 | 3 | 15/15 |
| 选中（core+命中的非核心 1 个） | 4 | 13/15 |

结论：任务集现在真的会触发核心外工具选择，但在这批文本工具表任务上，
selected 没有显示出高于 core/full 的 PASS（n=15/条件，差异不足以判定方向）。
这仍不是真实 tool-call harness：只能说明“删无关描述 + 补触发工具”在这批
任务上没有收益证据，不能据此说核心外智能选择无效。
