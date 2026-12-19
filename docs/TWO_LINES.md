# 两条线：轻需求线 / 重需求线

> **定位**：这是**横切约束**，不占版本号。它规定哪些能力 Light 线能做、哪些只有 Heavy 能做。
> 五份规划怎么分工见 [`PLANNING.md`](./PLANNING.md)；Heavy 的实现说明见 [`HEAVY.md`](./HEAVY.md)。

> 起因：P7（GRPO 训练）需要 GPU。如果把这个需求带进主项目，
> **别人部署这个项目就也得有显卡**——那等于把「手机能跑」这个核心优点弄丢了。
>
> 所以分线。核心原则：
>
> **算力可以集中，成果可以分发。**
>
> Heavy 线在你的一台机器上跑一次，产出「参数配置 + 训练好的小模型」；
> Light 线用户下载这些产物就能用，**不需要任何 GPU**。

---

## 1. 两条线是什么

| | **Light 线**（主线） | **Heavy 线**（可选） |
|---|---|---|
| 跑在哪 | 手机、树莓派、笔记本、任何有 Python 的机器 | 有 GPU 的工作站 / 云实例 |
| 依赖 | 标准库 + pytest（可选第三方都没有） | torch / transformers / optuna / vllm |
| 干什么 | 跑任务：编译 → 路由 → 执行 → 验证 → 记账 | 离线产出：参数搜索、模型训练、大规模评测 |
| 用户 | 绝大多数部署者 | 项目维护者 / 想自己调优的高级用户 |
| 需要 GPU | **不需要** | 需要（3B QLoRA 单张 24G 起） |
| 现在状态 | 已完整（475 测试） | `contract`/`eval`/`search` 可用；`train` 只有接口 |

**关键**：Light 线永远不 import Heavy 线。这条由测试强制（见 §5）。

---

## 2. 边界怎么划

### Light 线包含（现在 `pap/` 全部）

```
pap/          L0–L5 全部模块
protocol/     协议定义
golden/       金标（26 条，纯 JSON）
tests/        475 个测试
tools/        门禁与自检
experiments/  实验脚本（纯离线 + 少量 API 调用）
```

### Heavy 线包含（待建 `heavy/`）

```
heavy/
  search/     参数搜索：TPE-BO / NSGA-II / Shapley / 贪心消融
  train/      SFT / GRPO / on-policy 蒸馏
  eval/       千条评测集批量跑（多进程 + 结果聚合）
  contract/   产物规范与发布流程
```

### 交界处：只有「文件」，没有「import」

Heavy 线**不修改** `pap/` 的代码，只产出文件；Light 线**读取**这些文件。

| Heavy 产出 | Light 消费方式 |
|---|---|
| `config/params.json`（搜好的参数） | `pap/config.py` 读取，覆盖默认常量 |
| `models/pap-coder-3b/`（训练好的模型） | 部署成 OpenAI 兼容 API，`PAP_BASE_URL` 指过去 |
| `golden/` 扩充（near-miss 金标） | 直接是 JSON，Light 线原生支持 |
| `experiments/out/*.json`（评测结果） | 只读，用于报告 |

**这个设计的好处**：Light 用户拿到的就是几个文件，不需要装 torch、不需要显卡。

---

## 3. 契约：`config/params.json`

Heavy 线搜出的参数以纯 JSON 交付，Light 线读取时**不依赖 Heavy 的任何代码**。

```json
{
  "_meta": {
    "generated_by": "heavy/search/tpe_bo.py",
    "generated_at": "2026-12-XX",
    "eval_set": "golden-v2 (n=320)",
    "baseline": "hand-tuned 2026-12-06"
  },
  "ANCHOR_MIN_LINES": 48,
  "MAX_DETAIL_BYTES": 24000,
  "BIG_FILE_LINES": 150,
  "MAX_BAD_RETRY": 5,
  "guard_budget_base": 8,
  "claims_ttl_steps": 8,
  "test_roi_window": 10,
  "step_run_budget": 8000
}
```

加载顺序（后者覆盖前者）：

```
代码默认值  →  config/params.json（若存在）  →  环境变量  →  CLI 参数
```

**没有 `config/params.json` 时行为完全不变**——这是保证向后兼容的关键。

---

## 4. 分阶段落地

| 阶段 | 做什么 | 需要 GPU | 现在能做吗 |
|---|---|---|---|
| **S1** | 定边界 + 加边界测试 + 建 `heavy/` 骨架 | 否 | **现在做** |
| **S2** | `config/params.json` 加载机制 | 否 | 现在做 |
| **S3** | `heavy/eval/` 批量评测（千条集） | 否（CPU 并发） | **骨架已可用**（26 条），千条集待造 |
| **S4** | `heavy/search/` 参数搜索 | 否（CPU 就够，评估走 API） | **ablation 已可用**；TPE-BO 待 S3 |
| **S5** | `heavy/search/` NSGA-II / Shapley | 否（CPU） | 等 S3 |
| **S6** | `heavy/train/` 3B QLoRA GRPO | **是**（单张 24G） | 等轨迹库 |
| **S7** | 发布流程：模型 + 参数打包 | 否 | 参数打包已可用（`heavy/contract`）；模型待 S6 |

**注意 S4/S5 不需要 GPU**：TPE-BO 和 NSGA-II 本身是 CPU 算法，
昂贵的是「每次评估要调 API」。所以**参数搜索可以在 Light 机器上做**，
只是慢。真正需要 GPU 的只有 S6。

---

## 5. 边界怎么守

新增 `tests/test_line_boundary.py`：

```python
def test_light_never_imports_heavy():
    """pap/ 下任何模块都不许 import heavy.*"""
    for f in (ROOT / "pap").glob("*.py"):
        src = f.read_text()
        assert "import heavy" not in src and "from heavy" not in src

def test_heavy_requirements_isolated():
    """torch 之类的重依赖只许出现在 heavy/requirements.txt"""
    for f in (ROOT / "pap").glob("*.py"):
        src = f.read_text()
        for bad in ("import torch", "import transformers", "import optuna"):
            assert bad not in src

def test_light_runs_without_config():
    """没有 config/params.json 时，默认常量生效"""
    ...
```

三条断言，分别守住：**不 import、不引入重依赖、没有配置也能跑**。

---

## 6. 对别人的部署意味着什么

### 部署 Light 线（绝大多数人）

```bash
git clone <repo> && cd agent-pap
python3 -m pytest tests -q          # 475 个测试，无需任何第三方
export PAP_API_KEY=... PAP_BASE_URL=... PAP_OFFLINE=0
python3 -m pap.pipeline --demo
```

**不需要 GPU，不需要 pip install torch，手机能跑。**
想要更好的参数，下载一个 `config/params.json` 丢进项目根目录即可。

### 部署 Heavy 线（少数人）

```bash
pip install -r heavy/requirements.txt    # torch 等
# 需要 GPU
```

### 两条线共用同一个仓库

不是两个 repo，是同一个 repo 里两个目录 + 一条 import 禁令。
理由：金标、评测集、协议定义是共享的，分仓会导致版本漂移。

---

## 7. 为什么不是「全都要 GPU」

如果为了 P7 把 torch 变成主依赖：

- 手机装不了（torch 在 ARM + proot 下是灾难）
- 部署门槛从「有 Python」变成「有显卡」
- 95% 的使用者根本不需要训练，却要为此付代价

**分线的本质是：把「优化能力」和「使用能力」解耦。**
优化是一次性的（你在一台机器上做），使用是普遍的（所有人）。

---


---

## 9. 版本策略

### 核心定位

两条线的**底层逻辑是同一套**：协议 → 编译 → 路由 → 执行 → 验证 → 记账。
差别只在实现复杂度与成本：

| | Light | Heavy |
|---|---|---|
| 底层逻辑 | 同一套协议与执行模型 | 同一套 |
| 代码实现 | 直接、可读、手机能跑 | 更复杂（训练循环、搜索空间、分布式评估） |
| 单次运行成本 | 几毛钱、几秒 | 几元到几百元、几十分钟到几小时 |
| 出错代价 | 重跑一次 | 白跑几小时 |

所以**不需要两套版本号**——分成两套版本号反而会让共享部分
（`protocol/`、`golden/`）漂移。

### 版本号怎么走

**主版本号只跟 Light 线**：

```
v1.6   T7   上下文管理
v1.7   T9   引导提问
v1.8   T15  长任务自规划
v1.9   T10  并行 agent
v2.0   P0-P6（评测 / BO / Prompt / 审查 / 工具 / 长程 / 上下文）
```

Heavy 不占主版本号，因为**删掉它 Light 照样跑**。
Heavy 用独立的小版本：

```
heavy-v0.1   参数搜索（TPE-BO）
heavy-v0.2   NSGA-II / Shapley
heavy-v0.3   3B QLoRA GRPO
```

### 为什么 P0–P8 里只有 P7 算 Heavy

这是容易误判的地方——「贵」不等于「重」：

| 阶段 | 要 GPU 吗 | 归哪条线 |
|---|---|---|
| P0 评测基础设施 | 否 | Light |
| P1 参数 BO | 否（TPE 是 CPU 算法，贵在调 API） | Light |
| P2 Prompt 层 | 否（离线搜索） | Light |
| P3 审查 | 否（本地 pytest + hash） | Light |
| P4 工具剪枝 | 否（Shapley / NSGA-II 是 CPU） | Light |
| P5 长程 | 否（架构改动） | Light |
| P6 上下文 | 否（架构改动） | Light |
| **P7 训练** | **是** | **Heavy** |
| P8 元优化 | 否 | Light |

**八层里七层仍是 Light 线。** 所以版本规划不需要大拆。

### 产物必须声明兼容版本

Heavy 搜出的参数是**针对某个 Light 版本**的组合。
v1.6 搜出的 `ANCHOR_MIN_LINES=48` 拿到 v1.9 上可能反而更差——中间机制变了。

所以 `config/params.json` 必须带 `light_version`：

```json
{
  "_meta": {
    "light_version": "1.5.0",
    "heavy_version": "0.1.0",
    "eval_set": "golden-v2 (n=320)",
    "baseline": "hand-tuned 2026-12-06"
  },
  "ANCHOR_MIN_LINES": 48
}
```

**实际行为**（`pap/config.py` 的 `check_compat()`）：

- 主次版本不匹配 → 告警，**但仍然加载**（用户可能就想试）
- 未声明 `light_version` → 告警
- 告警是必须的：否则「参数为什么不如预期」会变成查不出来的谜

`pap/__init__.py` 的 `__version__` 是唯一来源，
`tests/test_version_sync.py` 保证它与 CHANGELOG 一致（反向验证过）。

### CHANGELOG 分两节

```markdown
## [v1.7.0] — 2026-12-XX
### Light
- T9 引导提问：`ask` 类任务 + 需求澄清状态机

### Heavy（可选，不影响 Light）
- heavy-v0.1：TPE-BO 参数搜索
  - 产物：`config/params.json`（适配 light 1.7.0）
```

分节的作用是让读者一眼看出**哪些改动会影响他**：
只装 Light 的人看到 `### Heavy` 就知道可以跳过。

### 为什么不做成两个仓库

用户在 README 里 `git clone` 拿到的是整个仓库，两条线在同一棵树上。
分仓会导致：

- `golden/`、`protocol/` 是共享的，两边各改一份必然漂移
- 版本对应关系从「一个 commit」变成「两张映射表」
- Heavy 的产物要发布，得再从另一个仓库搬

同一仓库 + 一条 import 禁令（`tests/test_line_boundary.py`）+ 分类 CHANGELOG，
比两个仓库轻得多。

---

## 10. 八层 ↔ 六层：两个正交维度

项目里有**两套分层**，它们是正交的，不能互相替代：

| 分层 | 依据 | 用途 | 编号 |
|---|---|---|---|
| **六层** | 技术栈 / 依赖方向 | 代码在哪、谁能 import 谁 | L0–L5 |
| **八层** | 优化目标 | 要调什么、指标归哪一类 | O1–O8 |

**为什么正交集**：一个优化目标会横跨多个技术栈层。例：
「O7 缓存」既涉及 `build_system`（L0，前缀要字节稳定），也涉及 `llm`（L2，拼请求）。
强行合并成一套会丢掉其中一个视角。

### 映射表

| 优化目标层 | 落在哪些技术栈层 | 当前状态 |
|---|---|---|
| **O1 prompt** | L0 `build_system`（system 段，**冻结**）+ user 段构造 | 部分（user 段已调过） |
| **O2 plan** | 无对应（当前是单任务闭环） | **不存在**（T15 才有） |
| **O3 tool_prune** | L2 `executor`（锚点展开）+ L4 工具质检 | 早期负结果，待复核（见 `TOOL_PRUNING_RECHECK.md`） |
| **O4 review** | L3 `audit`（自陈）+ T14（真审查） | 部分（T14 未做） |
| **O5 execute** | L5 `pipeline`/`step_run` + L2 `runner`/`executor` | 完整 |
| **O6 output** | L0 `envelope` | 完整（`invalid_envelope`） |
| **O7 cache** | L0 `build_system`（字节冻结）+ L2 `llm` | 完整（prefix cache 0.658） |
| **O8 context** | L2 `runner`（`ctx_delta`）+ L3 `progress` | 部分（锚点两阶段） |

**读法**：调 O6（输出规范性）时改的是 `envelope.py`；调 O3（工具剪枝）时
改的是 `executor.py` 的锚点逻辑和 L4 质检。八层告诉你**目标**，六层告诉你**文件**。

### 不改成八层目录的理由

33 个模块已实装六层，且分层由 `tests/test_layer_boundary.py` 强制
（A 层不得 import B 层）。改成八层目录要搬 26 个模块、改全部测试路径，
收益只是「目录名和优化目标对齐」——而映射表已经能做到这件事。

---

## 11. `light_fallback` 降级契约

### 它解决什么问题

之前的方案是「Heavy 产出 `config/params.json`，Light 读它」。漏洞在于：
**Light 用户想改参数怎么办？** 没装 Heavy 就没有搜索能力，只能手改 JSON。

降级契约的答案：**Heavy 的每个模块，在 Light 下都有语义等价的简化实现**，
接口一致，只是精度不同。

### 契约表

| Heavy 模块 | Light 降级实现 | 语义是否等价 |
|---|---|---|
| TPE-BO 参数搜索 | 读固定参数表（`config/params.json` 或代码默认） | 等价（参数值不同，接口相同） |
| NSGA-II 工具剪枝 | 静态裁剪清单（人工维护） | 等价（清单是人搜出来的） |
| MIPROv2 prompt 编译 | 预编译好的静态 prompt + 版本号 | 等价（编译产物就是 prompt） |
| Shapley 归因 | 单工具逐个消融（O(n) 而非 O(2ⁿ)） | **近似**，会漏交互效应 |
| GRPO 训练 | 不启用，用现有模型 + 规则 | 不等价（没有训练就没有） |
| 多保真 BO | 固定深度评估 | 等价（保真度固定为 1） |
| 元优化 meta-agent | 人工读日志 | 等价（就是人的慢速版） |

**唯一的真降级是 GRPO**——训练出来的模型在 Light 下根本不存在。
所以 P7 的产物是「模型文件」而不是「参数」，Light 用不了就是没有。

### 怎么落地

Heavy 模块必须声明降级实现，否则不许合入：

```python
# heavy/search/tpe_bo.py
LIGHT_FALLBACK = {
    "impl": "config.params:load",      # 降级到哪
    "semantics": "equivalent",          # equivalent | approximate | none
    "note": "读固定参数表，接口与搜索结果一致",
}
```

CI 检查（`tests/test_heavy_fallback.py`）：`heavy/` 下每个模块必须有
`LIGHT_FALLBACK`，且 `semantics` 字段合法。

**现状（v1.6.0）**：`eval/batch.py` 与 `search/grid.py` 都已声明，
`semantics` 都是 `equivalent`。`train/` 的语义是 `none`（训练出的模型在 Light 下确实不存在），
但它是包而非模块，不在这条检查的范围内 —— 它的降级写在 `train/STATUS` 里。

---

## 12. 共享层 owner 机制

**分线最大的死因是共享层无人管**——两边各改一点，最后合不回来。

### 共享内容与 owner

| 共享内容 | 位置 | owner | 另一线权限 |
|---|---|---|---|
| 协议定义 | `protocol/v1.yaml` | **Light**（唯一真相） | Heavy 只读 |
| 金标 | `golden/cases/*.json` | **两边都改**，但必须同 PR | — |
| 局部指标定义 | `pap/local_metrics` / `Result` 字段 | **Light** | Heavy 只读 |
| `config/params.json` 格式 | `pap/config.py` `OVERRIDABLE` 表 | **Light** | Heavy 按表产出 |
| 版本号 | `pap/__init__.py` `__version__` | **Light** | Heavy 声明兼容 |

### 规则

1. **共享内容改动必须在同一 PR 内同时更新两条线的测试**
2. 金标是唯一「两边都能改」的——因为 Heavy 要加 near-miss 样本，
   Light 要用它们跑回归。但必须同 PR，否则 Light 的基线会突然漂移。
3. 协议和版本号是 Light 单向所有：Heavy 只能声明「我适配哪个版本」，
   不能反过来要求 Light 改协议。

---

## 13. 实验日志规范

### 现状的问题

`experiments/out/*.json` 只有结果，**没有 commit 和 seed**——
换个时间重跑，结果不同却查不出为什么。

### 应记字段

```
timestamp, commit, profile, layer, param_json,
eval_version, seed, metric_json, note
```

| 字段 | 为什么必须 |
|---|---|
| `commit` | 不知道跑的是哪个版本，等于不知道结果属于谁 |
| `profile` | light / heavy，同一个参数在两条线结果不同 |
| `layer` | 调的是哪一层（O1–O8），否则归因无从谈起 |
| `param_json` | 这次改了什么 |
| `eval_version` | 金标集变了，历史结果就不可比 |
| `seed` | 本项目已实测：同配置跑四次通过数 8/9、6/9、6/9、7/9 |
| `metric_json` | 局部指标 + 端到端，不能只有 PASS/FAIL |

### 落地方式

新增 `experiments/out/log.tsv`（追加写），字段用 tab 分隔。
`functions` 写在 `tools/local_metrics.py` 旁边，共用同一套字段定义。

**已落地（2026-12-09）**：`tools/exp_log.py` 提供 `record()`，9 个写 `out/` 的实验全部接线，
`tools/check_exp_log.py` 是 `run.sh` 里的门禁（检查格式 + 接线）。
`out/*.json` 保留为明细，`log.tsv` 是索引。

---

## 14. 吸收自 `dsh-go项目结构与迭代计划.md` 的部分

那份文档假设的是「同一个 App 仓库、Android 运行时、八层目录」，
与当前项目形态不同。取其精华如下：

| 采用 | 落在 |
|---|---|
| 八层作为优化目标分类（与六层正交） | §10 |
| `light_fallback` 降级契约 | §11 |
| 共享层 owner 机制 | §12 |
| 实验日志字段规范 | §13 |
| 八层 × profile 的算法映射思路 | 见 `ROADMAP_FULL.md` §2 |

**不采用**：Android 运行时目录、`build.gradle.kts`、八层目录结构、
`dsh-go/` 命名、L1 提示词由 heavy 编译下发（当前 system 段字节冻结）。
## 15. 现状

| 项 | 状态 |
|---|---|
| 边界定义 | ✅ §1–§2 |
| 边界测试 `tests/test_line_boundary.py` | ✅ 9 条，反向验证过 |
| `heavy/` 骨架 | ✅ 目录 + README + requirements |
| `config/params.json` 加载 + 兼容检查 | ✅ `pap/config.py`（`check_compat`） |
| 版本号唯一来源 + 同步测试 | ✅ `pap/__init__.py` / `tests/test_version_sync.py` |
| 八层 ↔ 六层 映射 | ✅ §10 |
| `light_fallback` 契约 | ✅ 规范已定（§11），代码待 `heavy/` 有模块时落地 |
| 共享层 owner 机制 | ✅ §12 |
| 实验日志规范 | ✅ 已落地（§13）：`tools/exp_log.py` + `run.sh` 门禁 |
| 千条评测集 | ⏳ 需要造（P0） |
| 训练层 | ⏳ 需要 GPU + 轨迹库（P7） |
