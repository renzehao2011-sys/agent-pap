# 错误 → 门禁 转化表

> **记下来的错误，要么变成装置，要么变成流程。只躺着就是没有。**
>
> 每批工作收尾时扫一遍 `error-dataset` 的未覆盖项，能自动化的补门禁，不能的写进 checklist。

最后核对：2026-12-06，21 条 ERR + 5 条 AI-PAT。

---

## 一、已转化成装置（11 / 21）

| 错误 | 转化成了什么 | 类型 |
|---|---|---|
| ERR-002 单次通过率 | `lint_numbers` 数字口径检查 | 门禁 |
| ERR-003 5 次采样判稳定 | 同上（`n=` / `次` 强制） | 门禁 |
| ERR-004 `audit_fp` 从未运行 | 进 `run.sh` 第 4 道 | 门禁 |
| ERR-005 金标起始即通过 | `check_base_state.py` | 门禁 |
| ERR-007 `delta` 只传键 | `tests/test_context_hygiene.py` | 测试 |
| ERR-009 错函数名当新增 | `executor` 的 `wrong_func_name` 校验 | 代码 |
| ERR-012 `store.bump` 竞态 | 库内原子 UPDATE | 代码 |
| ERR-014 100% 当稳定 | `lint_numbers` 同 ERR-002 | 门禁 |
| ERR-015 恒真断言 | `mutation_check.py` + `chain_audit.py` | 门禁 |
| ERR-017 装置静默归零 | `gen_deps` 自检（模块 > 0 而边 = 0 → exit 1）<br>+ `test_import_parser_strips_pap_prefix` | 门禁 + 测试 |
| ERR-019 门禁数不符 | `lint_numbers.check_gate_count` | 门禁 |
| ERR-020 否定结论无样本 | `lint_numbers.check_negation` | 门禁 |
| ERR-021 实验不落盘 | `check_experiments.py`（第 8 道） | 门禁 |

## 一·五、ERR-022 已转化（2026-12-06）

| 错误 | 转化成了什么 |
|---|---|
| ERR-022 自陈当自审查 | `audit`：`C2=EMPTY` + NOW 声称完成 → `ASK_ME`；<br>`tests/test_audit.py` 两条正反测试；<br>`profile_check` 拆分「红线自查」与「能力状态」 |

覆盖率 **12 / 22**。

## 二、还没转化（10 / 21）

按「能不能机器判」分两类。

### A. 能机器判，还没做（5）

| 错误 | 缺什么装置 | 难度 |
|---|---|---|
| **ERR-001** 手写信封说「测试全绿」 | 断言「信封里的 verify 必须等于实际执行结果」。现在靠 `check_report()` 查格式，不查一致性 | 中 |
| **ERR-008** 内部键漏进上下文 | 扫 `build_user()` 输出里不许出现 `__error__` / `__refuse__` 这类双下划线键 | 低 |
| **ERR-016** `tar --exclude` 误伤 | 打包后断言文件数 ≥ 预期（现在靠人肉数） | 低 |
| **ERR-018** 减法写成替换 | 实验脚本里「去 X」的配置必须让结果变小 → 加断言 | 低 |
| **ERR-006** 把波动归因到 temperature | 难自动化：要区分「参数无效」和「采样噪声」。靠 T8b/D17 的样本量规则间接防 | 高 |

### B. 只能靠流程（5）

| 错误 | 为什么不能自动 | 写进了哪 |
|---|---|---|
| **ERR-010** bad_source 原因不回填 | 已修代码，但没有「下次忘回填」的守卫——需要断言 `ctx_delta` 带 `error` 字段 | 可做，见下 |
| **ERR-011** `conftest.py` 缺失 | 实验脚本 import 失败会直接报错，是「立刻能发现」型 | 不需要 |
| **ERR-013** 消融脚本硬编码 | 同上，硬编码会在别的任务上立刻炸 | 不需要 |
| **ERR-020** 部分 | 规则已自动化，但「选哪条金标做样本」仍需人判断 | 已进 `TODO` D17 的设计 |
| **ERR-021** 部分 | 落盘已自动化，「三态不许压成二态」仍需人看脚本判据分支 | 已进 ERR 预防清单 |

> 注：ERR-010 其实可以自动化——`tests/test_runner.py` 里加一条
> 「bad_source_retry 后 `ctx_delta` 必须含 `error`」。归到 A 类待做。

## 三、转化优先级

按「错了会静默扩散」排序：

1. **ERR-008**（内部键泄漏）——低难度，泄漏了不报错
2. **ERR-010**（原因不回填）——低难度，模型会在同一个坑重试
3. **ERR-016**（打包误伤）——低难度，文件静默丢失
4. **ERR-018**（减法写反）——低难度，结论方向反
5. **ERR-001**（信封造假）——中难度，最严重但改动面大
6. **ERR-006**——高难度，可能永远只能靠样本量规则间接防

---

## 四、AI-PAT 的转化（认知陷阱不进代码，进 checklist）

| 陷阱 | 转化 |
|---|---|
| AI-PAT-001 能力不足说辞 | `profile.RED_LINES` 禁 `self_grade_pass`；SOP 里「先指哪一行能修」 |
| AI-PAT-002 一次观测当结论 | `lint_numbers` 两类检查（数字口径 + 否定结论样本） |
| AI-PAT-003 改了没改对 | `mutation_check` + `gate_selfcheck` |
| AI-PAT-006 跳过需求 | `GOLDEN_SOP` 的需求门禁 |
| AI-PAT-007 装置报成功≠做了事 | `gen_deps` 自检 + `test_production_path_actually_archives` |

---

## 五、周期

**每批工作收尾时**做一次：

1. 扫 `error-dataset/errors/` 里状态为 `Open` 的条目
2. 对每条问：**「下次同样的错，有什么装置能立刻拦住？」**
3. 能 → 补门禁或测试，并删掉本文第二节对应行
4. 不能 → 写进 `GOLDEN_SOP` 的 checklist，并注明为什么机器判不了
5. 更新本文的覆盖率数字

**覆盖率要从 11/21 往上走。** 停在原地就说明这个流程没在跑。
