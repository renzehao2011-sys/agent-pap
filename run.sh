#!/bin/sh
# 19 项：快照 → 全链路 → 裁判体检 → 假阳性 → 金标体检 → 数字口径 → TODO 一致 → 记账诚实 → 记账数据 → 副作用 → 档位自检 → 实验日志 → 实验落盘 → 并发 → 链路审计 → 变异测试 → 金标规范 → 审查质量 → 全量测试
set -e
# demo 走独立库：原来直接跑 pipeline --demo，而 run_once 启动即 unlink(app.db)，
# 导致**每跑一次门禁就清空生产库**（实测把 42 次金标攒的 step=42 清成 step=6，见 ERR-024）。
# 用 export 而不是前缀，否则 lint_numbers 的 check_gate_count 认不出这是一条门禁命令。
export PAP_DB=demo.db
python3 tests/snapshot_tool.py --check
python3 -m pap.pipeline --demo
python3 -m pap.gate_selfcheck
# 裁判假阳性：只验「能判」不够，还要验「判得准」。本地跑，无 API。实测 0/14 误报、0/5 漏报。
python3 experiments/audit_fp.py > /dev/null
# 金标体检：起始即通过的任务测的是运气不是能力（第一次跑抓出 3/20 条）。
python3 tools/check_base_state.py
# 数字口径：README 里的通过率/命中率必须带采样次数。防的是 e02/e03 那类错误第四次发生。
python3 tools/lint_numbers.py
python3 tools/lint_todo.py
# 记账诚实性（D19 / ERR-023）：调模型的 run 必须记真 token，不能是字面量或模型自述
python3 tools/check_ledger_honesty.py
python3 tools/check_ledger_tokens.py
# 门禁副作用（D21 / ERR-024）：跑 demo 不许动生产库
python3 tools/check_db_side_effect.py
# 档位自检：保守档下 7 个危险动作必须全禁，红线任何档位不放行。
python3 tools/profile_check.py
# 实验落盘：有判据就必须写 out/*.json。防的是 ERR-021——
# c4_retention 打完结论就走人，README 里那个 0.658 至今查不到原始读数。
# 实验日志（S3）：字段齐全 + 没有「假装完整」的记录。
# 防的是「代码写对了但没人用」——13 个 out/*.json 里带 commit 的 0 个。
python3 tools/check_exp_log.py
python3 tools/check_experiments.py
# 链路审计：找「值传丢了但过程正常」的写法（ERR-007/008/009/015 的形状）。
# 并发与崩溃恢复（ERR-012 的预防，之前标了 [x] 但从没接入任何门禁 ——
# 实测 claims.append 有 read-then-write 竞态，40 条丢 20 条且静默）。
python3 experiments/concurrency_check.py > /dev/null
python3 tools/chain_audit.py
# 变异测试：把金标 base 故意改坏，看断言会不会变红。
# 金标 PASS 只说明模型写对了，不说明测试能抓住「写错」。防的是 ERR-015（恒真断言）。
python3 tools/mutation_check.py --sample 3
# 金标设计规范（T21）：字段/路径/测试结构与新金标参考解；测试防篡改由 golden runner 守。
python3 tools/lint_golden.py
# Q-FP（T20）：审查质量——假阳性、漏报、定位、正确部分保留率（带分母）。
python3 tools/qfp.py
python3 -m pytest tests -q
