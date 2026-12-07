# PAP Heavy 线（可选）

**这个包不是运行项目所必需的。** 删掉整个 `heavy/` 和 `config/`，
Light 线照常工作（317 个测试全绿）。

一句话：**Light 线负责「用」，Heavy 线负责「调」。**

---

## 装

```bash
pip install ./heavy                    # 核心：零第三方依赖
pip install "./heavy[search]"          # 可选：optuna / pymoo 加速
pip install "./heavy[train]"           # 需要 GPU，且训练未实现
```

**核心依赖是空的**，这是故意的 —— 装上 Heavy 不该拖进一堆东西。

---

## 四块

| 子目录 | 干什么 | 依赖 | 状态 |
|---|---|---|---|
| `contract/` | 产物契约：`config/params.json` 的 schema 与校验 | 标准库 | **可用** |
| `eval/` | 批量跑金标，算通过率/成本/区分度 | 标准库 + Light | **可用** |
| `search/` | 参数搜索：网格 / 随机 / 贪心消融 | 标准库 | **可用**（ablation） |
| `train/` | SFT / GRPO / 蒸馏 | torch + GPU | **接口与判据**，未实现 |

---

## 三分钟上手

```bash
# 1. 看有哪些参数、范围、建议档位（不调模型，零成本）
python3 -m heavy.search.grid --dry

# 2. 看金标集的形状（不调模型）
python3 -m heavy.eval.batch --dry

# 3. 校验一份参数能不能发布
python3 -c "
from heavy.contract import validate
errs = validate(open('config/params.json').read(), light_version='1.6.0')
print('不能发布：', errs) if errs else print('可以发布')
"

# 4. 真要搜（调 API，花钱）
python3 -m heavy.search.grid --strategy ablation --n 3 --reps 1
```

---

## 铁律：`pap/` 永远不许 import `heavy/`

由 `tests/test_line_boundary.py` 强制。交界处**只有文件，没有 import**：

```
heavy/  ──产出──▶  config/params.json      ──读取──▶  pap/config.py
heavy/  ──产出──▶  models/pap-coder-3b/    ──API───▶  PAP_BASE_URL
```

三种产物、三种消费方式，都是文件或 API，没有代码耦合。

### 契约一致性由测试守着

`heavy/contract.SPEC`（Heavy 认识的参数）和 `pap/config.OVERRIDABLE`
（Light 认识的参数）**键集合必须完全相同** —— `tests/test_contract_sync.py` 强制。

多一个：发布了但 Light 不认。
少一个：Light 支持但 Heavy 不产出。

---

## 两个容易被忽略的判据

### 1. 通过率 100% 是不可用的结果

如果一组参数让所有金标都过，它就没法跟别的配置区分了。
D16 在这个坑里栽过两次：做出「最优参数」，而实际上任何参数都一样。

所以 `eval.batch` 的报告里会明确标出：

```
⚠ 全部通过 —— 这组参数无法与其他配置区分（D16 的教训）
```

### 2. 参数是为某个 Light 版本搜的

代码默认值随版本变。**同一组参数在 1.5.0 上最优，在 1.6.0 上可能有害。**

所以 `params.json` 必须有 `_meta.light_version`，校验时会比对：

```
参数是为 Light 1.5.0 搜的，当前是 1.6.0 —— 代码默认值可能已变，这组参数不再有效
```

---

## 为什么默认不用贝叶斯优化

`optuna` 的 TPE-BO 把评估当黑盒反复调用，前提是**评估便宜**。

本项目的评估是调大模型 API：一次几秒到几十秒、还要花钱。
这个前提下，贝叶斯优化前 20 次采样和随机搜索没区别。

**所以默认 `ablation`（贪心消融）**：从默认出发，一次只动一个参数。
评估次数 `1 + m×(k-1)`，比全网格的 `k^m` 省得多，而且**每条参数的影响能单独看**——
知道「为什么」，不只是「哪组数字最高」。

代价：看不到参数间交互。所以它是第一步，不是最后一步。
等 `eval/` 有千条集之后，再考虑上 BO。

---

## 为什么训练是空的

训练需要 GPU，且前置条件不成立：

| 前置条件 | 现状 |
|---|---|
| 轨迹库（成功的多步执行记录） | 没有。`golden/` 是单轮补丁任务 |
| 评测集（千条级） | 26 条，不够算泛化 |
| GPU | 本机没有 |

**没有轨迹就训不出「会执行」的模型**，只能训出「会写代码」的，
而后者对 Light 线没有增量（Light 线本来就用现成的强模型）。

现在能做的一步：`heavy/eval/batch.py` 的批量结果**本身就是最原始的轨迹**
（任务 / 改了哪个函数 / 测试结果）。积累够了，`train.prepare()` 从里面抽。

**先攒 eval 数据，再谈训练。**

---

## 详见

- [`docs/TWO_LINES.md`](../docs/TWO_LINES.md) — 两条线的完整设计
- [`docs/PARAM_SENSITIVITY.md`](../docs/PARAM_SENSITIVITY.md) — 哪些参数测过、结论是什么
