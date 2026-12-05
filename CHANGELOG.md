# 变更记录

本项目从 `AgentCacheBoost` 独立出来，历史保留如下。

---

## [Unreleased] · 将发 v1.5.1

> **待办不写在这里。** 执行清单见 [`docs/TODO.md`](./docs/TODO.md)，
> 路线设计见 [`docs/FUTURE_PROJECTS.md`](./docs/FUTURE_PROJECTS.md)。

**版本归属（2026-12-06 校正）**：
`v1.5` 的主题是**参数敏感性扫描**，下面这些工作都属这条线，所以进 v1.5.1。
**v1.6 留给上下文管理（T7），不装这些。**

### 测量

- T1–T3：缓存状态澄清、`limit` 去留、死代码标注（`docs/DELETION_AUDIT.md`）
- T4–T5：补 179 行大文件金标 g21；`MAX_DETAIL_BYTES` 补测，抓到真问题后提到 32000
- T6：剩余 4 个参数扫描，2 个零敏感（`docs/PARAM_SENSITIVITY.md`）
- T8：自审查阈值——`0.97` 是死参数已删；`0.5` 双峰分布下标定
- T8b：`MAX_BAD_RETRY` / `guard_budget` **测不出来**，维持默认

### 待办治理

- D8：待办源合并为单一真相源（`docs/TODO.md`），CHANGELOG / FUTURE_PROJECTS 降级为指针
- 多口径核对补出 5 项漏记（D9–D12）

### 结构

- D9：`build_system(sections=, overrides=)` 段级参数化。**默认字节不变**（686/2100/1943/3761/2134/1996）
- 目录整理：26 个模块收进 `pap/` 包，6 个散落 `.md` 归档到 `docs/`
- T13：审查归档 `pap/reviews.py`（只写）+ `pap/reviews_query.py`（读），
  `gen_deps` 断言判定侧不得读历史审查

### 工具（未做）

- T11 可视化调参界面：读 `experiments/out/*.json`，滑块只预演不写回。见 `docs/FUTURE_PROJECTS.md`

### 记录

- ERR-017/018/019 与 AI-PAT-007 入库（error-dataset）
- 补上 SPEC 要求但一直缺失的三个目录索引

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
