# 从错误到门禁

> **2026-12-18 复核：本表是 2026-12-06 的 22 条错误快照，未随当前 31 条错误集同步。**
> 尤其 ERR-016~021 的编号/标题与 error-dataset 现在的错误对不上，请只当历史记录看。
> 现状以 error-dataset（31 条）+ `tests/err_registry.py`（pytest 守护映射）为准，本表待重写。

每个条目：**错误 → 为什么没被发现 → 现在由什么挡住**。
门禁必须能红（`tools/mutation_check.py` 反向验证）。

> **按形状归类看 [`ERROR_SHAPES.md`](./ERROR_SHAPES.md)**：2026-12-06 的 22 条错误归成 7 类形状，
> 每类指明现有防线与「能不能自动抓」。
>
> 本文件保留**逐条案例**（具体到行号的现场记录），形状视角在上面的文件。

---

## ERR-016 · 用 tar --exclude 删 README 误伤

`tar -x --exclude='README.md'` 把所有子目录 README 一起删了；改成 `--exclude='./README.md'` 又把旧版 126KB README 恢复回来。

**没被发现的原因**：没人核对删除后的目录。

**现在**：`docs/TODO.md` 记录每次删除的文件清单。

---

## ERR-017 · 承诺写进 TODO 但没做

PLAN.md 写了 D5/D11/D13，TODO 里没有对应执行项，后来全部遗忘。

**没被发现的原因**：PLAN 和 TODO 是两份文档，没人对账。

**现在**：`tools/lint_numbers.py` 的 `check_gate_count` 对账门禁数量；TODO 是唯一执行清单。

---

## ERR-018 · 改了模块但没跑测试

把 `select_tools` 逻辑改了，`tests/test_select_tools.py` 红着，先提交了。

**没被发现的原因**：本地跑测试靠自觉。

**现在**：`run.sh` 最后一道是 pytest，红了整体不过。

---

## ERR-019 · 「做了」和「测了」混为一谈

`verify(threshold=0.97)` 声称有阈值判定，实际参数从未被使用，`PASS(1.000)` 是字面量。

**没被发现的原因**：函数返回值看起来像有计算。

**现在**：该参数已从 `executor.py` 删除，docstring 明写「1.000 是字面量」。

---

## ERR-020 · 样本不足就下结论

T8b 用 n=2 就宣布「参数无效」，实际同配置跑 6 次是 3/6，方差压过信号。

**没被发现的原因**：没有「样本量够不够」的检查。

**现在**：`experiments/*.py` 里凡是做判定的，样本 <20 一律打 `样本不足，不出结论`。
`tools/lint_numbers.py` 的 `check_negation` 要求否定式结论同段写样本边界。

---

## ERR-021 · 没有留档

改完就记在脑子里，第二天重来。

**现在**：`experiments/out/*.json` 落盘，`tools/check_experiments.py` 强制有判据的实验必须有输出文件。

---

## ERR-022 · 自陈当自审查

`audit` 用模型自己的结构化自陈算一致性，被当成独立审查。

**没被发现的原因**：名字叫 audit，看起来像审计。

**现在**：`pap/audit.py` 的 docstring 明写「结构化自陈 + 一致性核验，不是自审查」；
T14 才是读 diff/测试/hash 的独立审查。`profile_check` 假检查已删。

---

## ERR-023 · 账本字段恒为 0，三层静默丢失（2026-12-06）

为了让 D15（`BUDGET=5000` 撞限率）有数据可标定，去跑金标攒 `runs.tokens_out`。
跑完 9 条，账本里 `tokens_out` **全是 0**。

追下去是**三层各自独立**的丢失，每层单独看都"没错"：

| 层 | 问题 | 后果 |
|---|---|---|
| 1. 谁来记 | `runner.drive` 是纯执行，账本归调用方；而 `golden/run.py` 和实验脚本**都没记账** | `runs`/`tests` 压根没有新行 |
| 2. 记什么 | `Result` 数据类里**没有** `tokens_in/out` 字段 | 调用方想记也无从取 |
| 3. 传什么 | `call=lambda s,u,m: {"text": llm.call(...)["text"]}` | 只取了 text，token 字段在中间层被丢掉 |

**为什么没被发现**：

- `runs` 表**有行**（老数据 3 行），看起来"账本在工作"
- 记账代码加上后，行数从 3 涨到 21，更像"好了"
- 唯一破绽是**某一列**全是 0 —— 而没人会去查单列分布

**这和 ERR-019 是同一族**：不是「没实现」，是「实现了但值是空的」。
区别在于 ERR-019 是一个函数的返回值，这里是**三个组件拼接后每层都失一点**，
任何一层单独 review 都会判"没问题"。

**现在**：

- `runner.Result` 带 `tokens_in/out` 累加（`pap/runner.py:59`）
- 两处 `call=` 都返回 `llm.call` 的完整 dict
- 金标记账标 `kind="golden"`，不与生产 `exec` 混

**还差一道门禁**：目前没有任何检查断言「记了账的 run 必须带 token」。
TODO 的 D19 补这条。在那之前，**「账本有数据」这个说法要带上「且 tokens_out>0」才算数**。

---

## ERR-024 · 每跑一次门禁就清空生产数据库（2026-12-06）

### 事情经过

D16 标定需要 40+ step 的真实数据。跑了 42 次金标（g01×10、g22×6、g23×6、g05×8、g21×12），
攒到 `step=42 / tests=44`。

跑完两次 `run.sh` 之后再看：**`step=6 / tests=8`**。

### 根因

`run.sh` 第 5 行是门禁的一部分：

```sh
python3 -m pap.pipeline --demo
```

而 `pipeline.run_once()` 开头：

```python
db = ROOT / "app.db"
if db.exists():
    db.unlink()          # demo 每次干净起跑
```

**demo 的清库逻辑和生产库是同一个文件。** 每跑一次门禁，`app.db` 就被删掉重建。

注释里写着「demo 每次干净起跑；**真实运行不删库**」——
但当时没有任何「真实运行」路径：所有入口（含 `--model`）都走 `run_once`，都删。

### 为什么没被发现

- 门禁一直是绿的，没人想过门禁有副作用
- `step=6` 这种小数字看起来只是「数据少」，不像「数据被清了」
- 42 → 6 之前，我没记住准确数值，只记得「四十多步」

**这又是「干净的结果掩盖真实故障」**：门禁通过、程序正常退出，
账本里也有行，只有把两次的 `step` 摆在一起对比才看得出来。

### 现在

- `pipeline` 支持 `PAP_DB` 指定库文件，`PAP_KEEP_DB=1` 保留现有数据
- `run.sh` 顶部 `export PAP_DB=demo.db`，demo 走独立库，**绝不碰 app.db**
- 验证：跑完 `run.sh`（exit=0）后 `step` 仍为 6，`demo.db` 独立生成

用 `export` 而不是写成命令前缀 `PAP_DB=demo.db python3 ...`：
`lint_numbers.check_gate_count` 靠「行首是 python3」数门禁条数，
写成前缀会让它少数一条，门禁数与 README 对不上。

### 还差一道门禁

目前没有检查断言「跑完门禁后 app.db 的 step 不回退」。
这类「工具污染自己的数据」的错误，现在只能靠记得对比。
TODO 的 D21 补这条。
