# 两条线：轻需求线 / 重需求线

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
| 现在状态 | 已完整 | 只有边界与契约，代码待写 |

**关键**：Light 线永远不 import Heavy 线。这条由测试强制（见 §5）。

---

## 2. 边界怎么划

### Light 线包含（现在 `pap/` 全部）

```
pap/          L0–L5 全部模块
protocol/     协议定义
golden/       金标（23 条，纯 JSON）
tests/        245 个测试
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
| **S3** | `heavy/eval/` 批量评测（千条集） | 否（CPU 并发） | 需要先造千条金标 |
| **S4** | `heavy/search/` TPE-BO | 否（CPU 就够，评估走 API） | 等 S3 |
| **S5** | `heavy/search/` NSGA-II / Shapley | 否（CPU） | 等 S3 |
| **S6** | `heavy/train/` 3B QLoRA GRPO | **是**（单张 24G） | 等轨迹库 |
| **S7** | 发布流程：模型 + 参数打包 | 否 | 等 S6 |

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
python3 -m pytest tests -q          # 245 个测试，无需任何第三方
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

## 8. 现状

| 项 | 状态 |
|---|---|
| 边界定义 | ✅ 本文档 |
| 边界测试 | ⏳ 待写（S1） |
| `heavy/` 骨架 | ⏳ 待建（S1） |
| `config/params.json` 加载 | ⏳ 待写（S2） |
| 千条评测集 | ⏳ 需要造（P0） |
| 训练层 | ⏳ 需要 GPU + 轨迹库（P7） |
