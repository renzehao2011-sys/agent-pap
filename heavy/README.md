# Heavy 线（可选）

**这个目录的代码不是运行项目所必需的。** 删掉整个 `heavy/` 和 `config/`，
Light 线照常工作（245 个测试全绿）。

## 它是什么

离线、一次性、重算力的工作：

| 子目录 | 干什么 | 需要 GPU |
|---|---|---|
| `search/` | 参数搜索：TPE-BO / NSGA-II / Shapley / 贪心消融 | 否（CPU 够，贵在评估调 API） |
| `train/` | SFT / GRPO / on-policy 蒸馏 | **是**（3B QLoRA 单张 24G 起） |
| `eval/` | 千条评测集批量跑 + 结果聚合 | 否（CPU 并发） |
| `contract/` | 产物规范：`config/params.json` 与模型发布 | 否 |

## 铁律

**`pap/` 永远不许 import `heavy/`。** 由 `tests/test_line_boundary.py` 强制。

交界处只有文件，没有 import：

```
heavy/  ──产出──▶  config/params.json      ──读取──▶  pap/config.py
heavy/  ──产出──▶  models/pap-coder-3b/    ──API───▶  PAP_BASE_URL
heavy/  ──产出──▶  golden/*.json           ──原生──▶  golden/run.py
```

## 为什么分开

如果为了训练把 torch 变成主依赖：
- 手机装不了（torch 在 ARM + proot 下是灾难）
- 部署门槛从「有 Python」变成「有显卡」
- 95% 的使用者不需要训练，却要为此付代价

分线的本质是把「优化能力」和「使用能力」解耦：
**优化是一次性的（一台机器做），使用是普遍的（所有人）。**

详见 `docs/TWO_LINES.md`。
