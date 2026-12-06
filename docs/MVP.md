# MVP：手机上能跑的完整闭环

> 目标不是「某个参数调到最优」，而是**证明这套东西真能对任意任务干活**。
> 全部在手机上（proot Ubuntu，无 GPU）跑通。

---

## 一条命令

```bash
python3 -m pap.run_task "修 src/calc.py：average 要处理空列表，返回 0 而不是除零" \
    --root /path/to/your/project
```

`--root` 下需要：

```
your-project/
  src/        要改的代码（*.py）
  tests/      验收测试（test_*.py）
  conftest.py 可选，把项目根加进 sys.path
```

执行完会打印：

```
[1] intent=mutate risk=L1 paths=['src/calc.py'] test=tests/test_calc.py
[2] system=1943B slot=v_project model=deepseek-flash
[3] turns=2/8 [observe,mutate] fmt_err=0 abort=-
[4] verify PASS(1.000)
[5] claim c_002 → 2 BACKED / 0 STALE

PASS  PASS(1.000)  2 轮 / 7.7s / 1483 token 出
```

---

## 与 `pipeline --demo` 的区别

| | `pipeline --demo` | `run_task.py` |
|---|---|---|
| 任务 | 硬编码 | **命令行任意任务** |
| 工作目录 | 硬编码 `demo_ws`，启动即重建 | **用户指定，只读不改建** |
| 执行 | 固定补丁（不调模型） | **真模型闭环** |
| 测试 | 硬编码 | **自动探测** |
| 用途 | 门禁：证明机器没坏 | **证明它能干活** |

两者的分工不能混：门禁要确定性（不能调模型），MVP 要真实性（必须调模型）。

---

## 三次实测（2026-12-06，手机端）

| # | 任务 | 结果 | 轮次 | 耗时 | token |
|---|---|---|---|---|---|
| 1 | `average` 处理空列表返回 0 | **PASS** | 2（observe, mutate） | 7.7s | 1483 |
| 2 | `truncate` 按显示宽度截断（中文算 2） | **PASS** | 4（含 1 次 wrong_func_name 后自纠） | 15.7s | 3144 |
| 3 | 测试文件歧义（不给 `--test`） | **正确报错** | — | — | — |

第 2 个任务更能说明问题：它比第 1 个难（要按 Unicode 显示宽度算），
模型中途写错了函数名，被 `wrong_func_name` 拦下后自己修正。**这条路径是活的。**

---

## 踩到的两个坑

### 坑 1：路径覆盖丢掉了 compiler 的精确提取

初版写的是：

```python
paths = args.paths or find_sources(root)   # 全部源码
ir["scope"]["paths"] = paths               # 把 compiler 的结果盖掉了
```

结果：任务说「改 `src/text.py`」，但 allowlist 里 `src/calc.py` 也在。
模型如果改错了文件，只要目标文件的测试过了，**结果照样 PASS** —— 静默错误。

`compiler.compile_intent()` 本来就能从任务里提取路径：

```
"改 src/text.py 的 truncate"     → ['src/text.py']
"把所有函数都加类型注解"          → []（没点名，才对）
```

改成优先级：**命令行 > 任务文本 > 全部源码**。

### 坑 2：写了个假测试

`test_task_path_wins_over_all_sources` 第一版在测试里把优先级逻辑**复刻了一遍**：

```python
ir = compiler.compile_intent("改 src/a.py 的 x")
from_task = [p for p in (ir["scope"]["paths"] or []) if (tmp_path / p).exists()]
paths = from_task or find_sources(tmp_path)      # ← 这是测试自己算的
assert paths == ["src/a.py"]
```

反向验证时把真实代码改坏，**测试照样绿**。因为断言的是测试自己的逻辑，不是产品代码。

修法：把决策抽成 `resolve_paths()` 纯函数，`main()` 和测试**都调它**。
改坏后再验证，`1 failed`。

> 这个错误和 ERR-022（`profile_check` 假检查）同一形状：
> **测试看起来在检查，实际在自说自话。**
> 判断标准只有一条：**把产品代码改坏，它会不会红。**

---

## 这条路不需要 GPU

`run_task.py` 全程只用：

- 标准库
- 一次 LLM API 调用（每次 1500–3200 token）
- 本地 pytest

**没有任何 Heavy 线的依赖。** `heavy/` 和 `config/` 全部删掉，它照常工作。

这也是分两条线的意义（见 `docs/TWO_LINES.md`）：
优化能力可以需要显卡，**使用能力必须手机能跑**。

---

## 现在能做的与还不能做的

**能**：

- 单文件、单测试的任务闭环（改函数 / 改 docstring / 加逻辑）
- 自动探测源码与测试，多测试时明确报歧义
- 记账（runs / tests / claims），证据 hash 绑定
- 失败时给出失败码（`E_MAX_TURNS` / `E_UNPARSABLE` / `E_BAD_SOURCE`…）

**还不能**：

- 多文件联动修改（allowlist 支持多个，但没测过跨文件依赖）
- 自身没有测试的项目（必须先有验收测试才能 verify）
- 长程多步任务（现在是单任务闭环）

---

## 下一步（轻量线内）

| # | 做什么 | 为什么 |
|---|---|---|
| 1 | 多文件任务实测 | 现在只测过单文件 |
| 2 | `config/params.json` 接入各模块（S2） | 让 Heavy 线的参数产物真的生效 |
| 3 | 失败任务的诊断输出 | 现在只给失败码，不给「卡在哪一步」 |
| 4 | 更多 near-miss 金标（D23） | 96% 通过率的集合标不出任何参数 |

GPU 相关的（P7 训练、大规模搜索）全部推后，等 Light 线 MVP 稳定再说。
