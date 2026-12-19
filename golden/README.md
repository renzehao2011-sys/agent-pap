# golden/ —— 金标与测量

| 文件 | 作用 |
|---|---|
| `cases/*.json` | 26 条金标任务（task / base / test；新条目带 reference） |
| `build_cases.py` | 初始 20 条的生成脚本（后补 6 条直接落 JSON） |
| `legacy_no_reference.txt` | T21 前无 reference 的 26 条 legacy 名单 |
| `guard.py` | 运行期测试防篡改守卫 |
| `run.py` | 逐条跑一次，留五步记录 |
| `repeat.py` | **双指标测量**：p1（首次）与 P3（重试 3 次） |
| `repeat.example.json` | 双指标的输出样例（2 条 × 9 次，验证用，非完整结果） |

## 测量口径（2026-11-30 起）

**不再报单一「通过率」，也不再用「稳过/稳挂/边缘」分类** —— 5 次采样分不出 p=0.4 与 p=0.8。

```
p1 = 通过次数 / 总次数          首次体验
P3 = 成功组数 / 总组数          每组 3 次，组内至少 1 次过即成功
```

**P3 必须实测**，不能用 `1-(1-p1)^3` 换算 —— 那个公式假设 p 是常数，而 p 在漂移。

**输出必带时间窗**：`01:26–01:30`。跨窗口不可比。

## 成本

设计约束见 [`docs/GOLDEN_NORM.md`](../docs/GOLDEN_NORM.md)；
机器检查 `python3 tools/lint_golden.py`（含新金标参考解验证与 legacy 豁免）。

| 用途 | 命令 | 调用数 | 时间 |
|---|---|---|---|
| 快速验证 | `REPEAT_LIMIT=2 REPEAT_RUNS=9 python3 repeat.py` | 18 | ~10 分钟 |
| 完整基线 | `python3 repeat.py`（默认 21 次/条） | 420 | ~8.5 小时 |

断点续跑：每条跑完写 `repeat_partial.json`，重跑自动跳过已完成。
