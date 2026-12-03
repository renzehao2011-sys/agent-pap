# agent-pap

**Personal Agent Protocol** — 一个把「AI 改代码」变成可度量、可复现、可审计的全流程协议实验台。

[English](./README.en.md) · [变更记录](./CHANGELOG.md)

---

## 这是什么

让 AI 帮你改代码，最大的问题不是它写不出来，而是**你没法判断它到底行不行**：

- 跑一次过了，是真会还是运气？
- 测试全绿，是代码对还是**测试没在测东西**？
- 模型说「这个做不到」，是能力边界还是**你自己代码里的 bug**？

这个项目把这三件事做成了**机制**：

| 问题 | 机制 |
|---|---|
| 跑一次过了算不算数 | 金标 × 重复采样，报 `p1` 与 `P3` 双指标 |
| 测试绿了算不算数 | **变异测试**：把代码故意改坏，看断言会不会红 |
| 「做不到」算不算结论 | 强制给出失败点的代码坐标，禁止用「能力不足」解释 |

---

## 一句话架构

```
任务 → 编译器(IR) → 路由 → 装配 system+user → 执行体(observe/mutate/verify) → 五步记录
                    ↑
              字节冻结的 system 段（缓存命中率的地基）
```

**分层**（上层可调下层，反向禁止，有测试守着）：

| 层 | 内容 |
|---|---|
| L0 | `build_system` / `envelope` — 纯函数，system 段字节冻结 |
| L1 | `compiler` / `router` / `session` |
| L2 | `runner` / `executor` / `code_anchors` / `llm` |
| L3 | `store` / `claims` / `ledger` / `progress` / `audit` / `handoff` |
| L4 | 工具质检 |
| L5 | `pipeline` / `regress` / `gate_selfcheck` / `step_run` |

---

## 三条硬约束（这是项目的地基）

### 1. system 段字节冻结

`build_system()` 的输出**一个字节都不许变**。变了缓存命中率归零，成本翻倍。

- 快照守门：`python3 tests/snapshot_tool.py --check`
- 报告类字段一律进 user 段，不进 system

### 2. 执行体只认三种动作

`observe` / `act` / `verify`。`act` 默认 `dry_run`，`risk=L2` 永不 apply。
输出 `<tool_call>` 视为格式错误，重试一次仍犯 → `FAIL(E_ACTION_CHANNEL)`。

### 3. 结论必须带口径

README 里任何通过率、命中率，**同一行**必须带 `n=` 或「次」或「单次」。
由 `tools/lint_numbers.py` 强制，不够就不许提交。

---

## 实测数据

### 金标通过率

| 时间点 | 结果 | 口径 |
|---|---|---|
| 首跑 | 29/60 = 48% | n=60，20 条 × 3 次 |
| 修重试原因回填 | 54/60 = 90% | 同上 |
| 修完三处静默缺陷 | **60/60 = 100%** | n=60，872 秒，单模型 |

**注意口径**：3 次/条的样本只能说明「这批没掉」，不是「稳定 100%」。
全部 60 条均为 `verify: PASS(1.000)`，非 `NOT_RUN`。

### 变异测试

| 范围 | 结果 |
|---|---|
| 全量（262 个变异） | **259/262 = 99%** |
| 门禁采样（68 个） | **68/68 = 100%** |

存活变异全部是「未覆盖变异」（金标只测任务相关分支），属设计如此。

### 缓存

| 槽 | system 字节 | 命中率 | 结构天花板 |
|---|---|---|---|
| v_lean（默认） | 686B | — | — |
| v_project | 1943B | 0.674 | 0.667 |
| v_rich | 3761B | 0.834 | 0.830 |

`v_lean` 保持默认：6 轮成本 0.001003 vs 0.001232 元，质量 3/3 vs 0/3。

---

## 快速开始

```bash
# 全部门禁（九道，约 90 秒）
bash run.sh

# 单独跑测试
python3 -m pytest tests -q

# 金标（确定性，无模型调用）
python3 golden/run.py

# 变异测试
python3 tools/mutation_check.py --sample 3

# 接真模型
export PAP_API_KEY=sk-xxx
export PAP_BASE_URL=https://api.deepseek.com/v1
export PAP_OFFLINE=0
python3 pipeline.py --model=deepseek-flash --demo
```

---

## 九道门禁（`run.sh`）

```
自检            tests/snapshot_tool.py --check     system 字节没变
全链路          pipeline.py --demo                 五步跑通
裁判体检        gate_selfcheck.py                  裁判自己判得对
假阳性          experiments/audit_fp.py            0/14 误报、0/5 漏报
金标体检        tools/check_base_state.py          起始不能直接通过
数字口径        tools/lint_numbers.py              结论必须带 n
变异测试        tools/mutation_check.py            断言能抓住错误
全量测试        pytest tests -q                    191 条
```

---

## 目录

```
agent-pap/
├── build_system.py        L0：system 段装配（字节冻结）
├── envelope.py            L0：META/DELTA/NOTE 三区信封
├── compiler.py            L1：自然语言 → IR
├── router.py              L1：路由决策
├── runner.py              L2：执行体主循环
├── executor.py            L2：动作执行（含 replace_function）
├── code_anchors.py        L2：代码锚点（>40 行文件走两段式）
├── llm.py                 L2：模型调用（重试/超时/离线开关）
├── store.py               L3：原子计数
├── claims.py              L3：证据账本（hash 失效即 STALE）
├── pipeline.py            L5：全链路编排
├── golden/                20 条金标 + 执行器 + 重复度量
├── tests/                 191 条测试
├── tools/                 门禁脚本（lint / 变异 / 依赖图）
├── docs/                  架构、记录规范、后续计划
├── dsh/                   dsh-go 适配（v0.0.2 引入）
└── errors/                v0.9 时期的错误档案（已迁移至 error-dataset）
```

---

## 版本

| 版本 | 内容 |
|---|---|
| **v0.0.1** | 项目最初四文件（LICENSE / README / CHANGELOG / .gitignore） |
| **v0.0.2** | 第一次 dsh-go 适配（`dsh/` 目录） |
| v0.9 | 协议实验仓：24 模块、162 测试、依赖图、A 类验收 |
| v1.0 | 20 条金标、五步记录、重复度量、越层依赖 7→0 |
| v1.1 | 观察上限 2、unsupported 细分、docstring 单独替换 |
| v1.2 | 三处静默缺陷、基线 48%→100%、变异测试 |

详见 [CHANGELOG.md](./CHANGELOG.md)。

---

## 设计取舍（都是踩过坑才定下的）

| 决定 | 为什么 |
|---|---|
| system 段字节冻结 | 缓存按 128 token 块命中，改一个字节整块失效 |
| 锚点两段式 | >40 行文件先给结构，模型要细节再给全文，省 71% 上下文 |
| 工具列表不裁剪 | 实测 12→1 个工具，PASS 从 30/30 掉到 26/30 |
| 变异 kill rate 不要求 100% | 金标是针对性验证，要求 100% 会逼出凑数断言 |
| 「能力不足」是禁用词 | 四次「做不到」，四次都是链条丢了信息 |

---

## 相关仓库

- [error-dataset](https://github.com/renzehao2011-sys/error-dataset) — 错误档案（15 ERR + 3 AI-PAT + 3 ADR）
- [AgentCacheBoost](https://github.com/renzehao2011-sys/AgentCacheBoost) — 早期母仓库（本项目从这里独立出来）

---

## License

MIT，见 [LICENSE](./LICENSE)。
