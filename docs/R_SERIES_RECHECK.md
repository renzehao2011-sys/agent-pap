# R 系列复核预注册（2026-12-22 第二轮）

> 本文件先登记判据与条件，再运行；结果追加在文末。
> 依据 `docs/EARLY_NEGATIVE_RECHECK.md` R1–R7；R2 已由
> `TOOL_PRUNING_RECHECK.md` 的 90-call 记录覆盖，R5 由
> `V_LEAN_AUDIT.md` / `EARLY_OPTIMIZATION_AUDIT.md` 的 60-run runner 对照覆盖。
> 本轮补跑 R1、R3、R4、R6、R7；不修改旧结果文件，不把它们覆盖。

## 共通条件与门禁

- 运行前/后：`agent-pap` 的 `python3 -m pytest tests -q` 与 `bash run.sh`
  必须全绿；`pap-longrun` 的 `python3 -m pytest tests -q` 与
  `error-dataset` 的 `./run.sh` 必须全绿。
- 模型：R1/R3/R6 用 `deepseek-flash`，R4 用 `deepseek-v4-pro`；
  密钥只从本机环境变量读取（`/root/.config/pap/.env`），不落盘。
- 不修改 `v_lean` 默认或 accepted 夹具；结果文件写 `experiments/results/`。
- 旧 `experiments/results/*.json` 保留不动；新文件用 `*_recheck.json`。

## R1 输出信封 / NOTE 封顶

- 脚本：`experiments/r1_output_recheck.py`
- 输出：`experiments/results/r1_output_recheck.json`
- 条件：6 个 coupon 任务 ×5 次；A 裸输出 / B 用户末尾附三区模板
  （代码块放 NOTE 后、NOTE≤120）；`ab._call` 温度 0，budget 5000。
- 记录：tokens_out 中位、字符数、代码/PASS、B 的 `E.parse` 成功、
  `E.check` 成功、NOTE 长度、错误原因。
- 判据：只报当前读数；不得再用“结构合规 3/3/多轮 drift 0”这类无原始数据说法。

## R3 ACCEPT 末尾禁令

- 脚本：`experiments/r3_accept_recheck.py`
- 输出：`experiments/results/accept_recheck.json`
- 条件：system 固定 v_lean；B（骨架+完整 docstring）与 ACCEPT（B+末尾硬约束）；
  coupon 6 任务×5、numeric 3 任务×5；温度 0，budget 5000。
- 记录：分域 PASS、字段漂移/不出码/其它；不合并两域。
- 判据：只报告当前两域 census；不把“未进产品”的旧状态当验证结果。

## R4 v4-pro 可测性

- 脚本：`experiments/r4_probe_ceiling_recheck.py`
- 输出：`experiments/results/probe_ceiling_recheck.json`
- 条件：T2 任务，deepseek-v4-pro，budget 16000，B / ACCEPT 各 1 次；
  记录 finish / reasoning / out / code / pass / 错误。
- 判据：任一 `finish=length` → `verdict=untestable`；否则 testable。
  只回答当前链路可测性，不外推方向有效性。

## R6 温度控制

- 脚本：`experiments/r6_temperature_recheck.py`
- 输出：`experiments/results/temperature_recheck.json`
- 条件：system=v_lean，3 个 coupon 任务（T1/T2/T3）；温度 0.0 与 1.0 各
  同任务重复 3 次（18 calls），budget 5000。
- 记录：同温三次的正文 sha 是否相同、out/chars、PASS、finish。
- 判据：只报当前 endpoint 的重复输出差异，不据此宣称“端点支持/忽略温度”的永久机制。

## R7 缓存命中率

- 脚本：`experiments/r7_cache_recheck.py`
- 输出：`experiments/results/cache_recheck.json`
- 条件：deepseek-flash；v_lean / v_project / v_rich 各同对话 6 跳
  （user 逐跳变化），共 18 calls。
- 记录：每跳 hit/miss/total/out；首跳与后续均值分开；系统字节。
- 判据：只报当前 endpoint 的命中序列，不要求复现旧 0.93。

## 运行状态

- [x] 预注册写入本文件与各脚本文件头
- [ ] R1
- [ ] R3
- [ ] R4
- [ ] R6
- [ ] R7
