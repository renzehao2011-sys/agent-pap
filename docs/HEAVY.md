# Heavy 包：现状与边界

> 这是 `heavy/` 的**实现说明**。设计动机见 [`TWO_LINES.md`](./TWO_LINES.md)。

## 一句话

**Light 线负责「用」，Heavy 线负责「调」。** 两者在同一个仓库，靠一条 import 禁令分开。

---

## 四块的状态

| 子目录 | 状态 | 依赖 | 行数 |
|---|---|---|---|
| `contract/` | **可用** | 标准库 | ~180 |
| `eval/` | **可用** | 标准库 + Light | ~200 |
| `search/` | **可用**（ablation） | 标准库 | ~230 |
| `train/` | **只有接口** | torch + GPU | ~70 |

---

## 为什么 `train/` 是空的

前置条件一个都不成立：

| 前置条件 | 现状 |
|---|---|
| 轨迹库（成功的多步执行记录） | 没有。`golden/` 是单轮补丁任务，不含多步轨迹 |
| 评测集（千条级） | 26 条，不够算泛化 |
| GPU | 本机没有 |

**没有轨迹就训不出「会执行」的模型**，只能训出「会写代码」的，
而后者对 Light 线没有增量 —— Light 本来就用现成的强模型。

`train/STATUS` 里记了这三条，跑 `python3 -c "from heavy import train; print(train.status())"` 能看到。

**现在能做的一步**：`heavy/eval/batch.py` 的批量结果本身就是**最原始的轨迹**
（任务 / 改了哪个函数 / 测试结果）。积累够了，`train.prepare()` 从里面抽。

**先攒 eval 数据，再谈训练。**

---

## 三个设计决定

### 1. 核心依赖为空

`pyproject.toml` 的 `dependencies = []`。装上 Heavy 也只有一个纯 Python 包。

`optuna` / `pymoo` 在 `[search]` extras 里，`torch` 等 在 `[train]` 里。

**理由**：Heavy 的核心能力（契约校验、批量评测、贪心消融）全是标准库能做的。
贝叶斯优化是**优化**，不是**必要**。

### 2. 默认策略是贪心消融，不是贝叶斯

`optuna` 的 TPE-BO 把评估当黑盒反复调用，前提是**评估便宜**。
本项目的评估是调大模型 API：一次几秒到几十秒、还要花钱。

这个前提下，贝叶斯优化前 20 次采样和随机搜索没区别。

**ablation**：从默认出发，一次只动一个参数。评估次数 `1 + m×(k-1)`，
比全网格的 `k^m` 省得多，而且**每条参数的影响能单独看** —— 知道「为什么」。

代价：看不到参数间交互。所以它是第一步，不是最后一步。

### 3. 每个模块必须声明 `LIGHT_FALLBACK`

`docs/TWO_LINES.md §11` 的降级契约：Light 用户没装 Heavy 时，仍要能改参数、能跑。

| 模块 | 降级到 | 语义 |
|---|---|---|
| `eval/batch.py` | `golden/run.py`（单条五步记录） | `equivalent` |
| `search/grid.py` | `config/params.json`（手改或默认值） | `equivalent` |

`tests/test_heavy_fallback.py` 强制。**这条测试在 `heavy/` 空着时是绿的**
（骨架阶段），模块落地后自动开始生效 —— 这次就是它抓到了我漏声明。

---

## 两个判据（容易被忽略）

### 通过率 100% 是不可用的结果

如果一组参数让所有金标都过，它就没法跟别的配置区分。
D16 在这个坑里栽过两次：做出「最优参数」，实际任何参数都一样。

`eval.batch` 的报告会明确标出：

```
⚠ 全部通过 —— 这组参数无法与其他配置区分（D16 的教训）
```

### 参数是为某个 Light 版本搜的

代码默认值随版本变。同一组参数在 1.5.0 上最优，在 1.6.0 上可能有害。

所以 `params.json` 必须有 `_meta.light_version`，`contract.validate()` 会比对。
`tests/test_heavy_package.py::test_version_matches_light` 保证 Heavy 的版本跟 Light 同步。

---

## 本机能验证什么、不能验证什么

**能**（`tests/test_heavy_package.py`，9 条）：
- pyproject 语法、包声明与实际目录一致、版本同步、核心依赖为空、模块可 import

**不能**：真正构建 wheel。本机**没有 setuptools**（离线环境装不上）。

所以 `pip install ./heavy` **没有在本机验证过**。在能联网的机器上跑一次才算真验过。
这条写在这里不是免责 —— 是提醒下一个改这个包的人。

---

## 用法速查

```bash
# 看参数空间（零成本）
python3 -m heavy.search.grid --dry

# 看金标集形状（零成本）
python3 -m heavy.eval.batch --dry

# 校验一份参数能不能发布
python3 -c "
from heavy.contract import validate
from pap import __version__
errs = validate(open('config/params.json').read(), light_version=__version__)
print(errs or '可以发布')"

# 真跑搜索（调 API，花钱）
python3 -m heavy.search.grid --strategy ablation --n 3 --reps 1

# 看训练线为什么是空的
python3 -c "from heavy import train; print(train.status())"
```
