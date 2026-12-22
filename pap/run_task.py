"""对真实任务跑一次完整闭环 —— MVP 入口。

和 `pipeline --demo` 的区别：

| | `pipeline --demo` | `run_task.py` |
|---|---|---|
| 任务 | 硬编码 TASK | **命令行给的任意任务** |
| 工作目录 | 硬编码 `demo_ws`，启动即重建 | **用户指定，只读取不改建** |
| 执行 | 固定补丁（不调模型） | **真模型闭环** |
| 测试 | 硬编码 `tests/test_coupon.py` | **自动探测** |
| 用途 | 门禁（证明机器没坏） | **证明它真能干活** |

    python3 -m pap.run_task "把 stack 改成返回 int" --root /tmp/proj
    python3 -m pap.run_task "..." --root /tmp/proj --model deepseek-flash --slot v_project

`--root` 下需要：`src/*.py`（要改的代码）+ `tests/test_*.py`（验收测试）。
两者都没有时用 `--paths` / `--test` 手动指定。
"""
from __future__ import annotations

import argparse
import json
import pathlib
import sys
import time

from pap import claims as C
from pap import config as _cfg
from pap import context as ctxmod
from pap import context_policy as CP
from pap import compiler, envelope as E, inspect as insp, ledger, llm, runner, store
from pap import build_system as bs

HINT = ("\n\n# 输出格式（必须遵守）\n"
        "每一轮回复必须以 `=== META ===` 开头，按下面的三区模板给；"
        "META 七行逐字照抄字段名、顺序与宽度（不许省略、合并或改顺序）：\n"
        + E.ENV_SPEC["literal_template"].rstrip() +
        "\n代码块放在 NOTE 之后（代码块不算 NOTE 内容）；NOTE 不超过 120 字。\n"
        "不要用 Markdown 代码围栏包住整个回复，不要输出 tool_call，"
        "不要在 META 前后加解释或尾随文字。\n"
        "# 改源码的写法\nDELTA 写 `- mut: <路径>#/函数名`，代码块只放那一个函数的完整源码。\n"
        "# 只改 docstring 时：写 `- mut: <路径>#/函数名.__doc__`，代码块里只放 docstring 字符串。\n"
        "# 路径\n路径必须逐字照抄任务里给出的那个，不要自己拼。\n")


def resolve_paths(root: pathlib.Path, task: str, cli_paths: list[str] | None = None) -> list[str]:
    """决定 allowlist 里放哪些文件。

    优先级：命令行 --paths > 任务文本里点名的文件 > 全部源码。

    **任务文本优先于「全部源码」是关键**：任务说「改 a.py」时，
    如果 allowlist 含 a.py 和 b.py，模型改了 b.py 也可能让 a.py 的测试通过，
    结果是 PASS 但改错了地方 —— 静默错误。

    抽成纯函数是为了能被测试直接调用。复刻逻辑的测试是假测试：
    改坏真实代码它照样绿（实测过）。
    """
    from_task = [p for p in (compiler.compile_intent(task)["scope"]["paths"] or [])
                 if (root / p).exists()]
    return cli_paths or from_task or find_sources(root)


def find_sources(root: pathlib.Path) -> list[str]:
    out = [str(p.relative_to(root)) for p in sorted((root / "src").glob("*.py"))]
    if not out:
        out = [str(p.relative_to(root)) for p in sorted(root.glob("*.py"))]
    return out


def find_test(root: pathlib.Path) -> str | None:
    """自动探测验收测试。优先 tests/ 下，其次根目录。多个时报告并要求指定。"""
    cands = sorted((root / "tests").glob("test_*.py")) if (root / "tests").is_dir() else []
    if not cands:
        cands = sorted(root.glob("test_*.py"))
    if len(cands) == 1:
        return str(cands[0].relative_to(root))
    return None if not cands else "AMBIGUOUS:" + ",".join(
        str(p.relative_to(root)) for p in cands)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="pap run_task", description="对真实任务跑一次完整闭环")
    ap.add_argument("task", help="自然语言任务描述")
    ap.add_argument("--root", required=True, help="项目根目录（含 src/ 与 tests/）")
    ap.add_argument("--paths", nargs="*", help="允许改的文件（默认自动探测 src/*.py）")
    ap.add_argument("--test", help="验收测试文件（默认自动探测 tests/test_*.py）")
    ap.add_argument("--model", default="deepseek-flash")
    ap.add_argument("--slot", default="v_project")
    ap.add_argument("--turns", type=int, default=None, help="最大轮次（默认 guard_budget）")
    ap.add_argument("--db", default="app.db", help="账本数据库")
    ap.add_argument("--json", action="store_true", help="只输出 JSON 结果")
    args = ap.parse_args(argv)

    root = pathlib.Path(args.root).resolve()
    if not root.is_dir():
        print(f"错误：{root} 不是目录", file=sys.stderr)
        return 2

    # 1. 探测输入
    ir_pre = compiler.compile_intent(args.task)
    paths = resolve_paths(root, args.task, args.paths)
    if not paths:
        print("错误：找不到可改的源码（src/*.py 或根目录 *.py）", file=sys.stderr)
        return 2
    test_path = args.test
    if test_path is None:
        found = find_test(root)
        if found is None:
            print("错误：找不到验收测试（tests/test_*.py）", file=sys.stderr)
            return 2
        if found.startswith("AMBIGUOUS:"):
            print(f"错误：测试文件不唯一，用 --test 指定：{found[10:]}", file=sys.stderr)
            return 2
        test_path = found

    log = (lambda s: None) if args.json else (lambda s: print(s, flush=True))
    t0 = time.time()

    # 2. 编译 → IR（含 scope / risk / budget）
    conn = store.connect(root / args.db) if (root / args.db).exists() else store.connect(
        pathlib.Path(store.__file__).resolve().parent.parent / args.db)
    ir = ir_pre
    ir["scope"]["paths"] = paths
    mandate = dict(ir["mandate"])
    mandate["intent"] = ir["intent"]
    mandate["scope"]["paths"] = paths
    mandate["allowlist"] = list(paths)  # ok: paths 是已解析的文件列表，不是 dict
    log(f"[1] intent={ir['intent']} risk={mandate['risk']} paths={paths} test={test_path}")

    # 3. 装配
    asm = bs.assemble(ir, slot=args.slot)
    log(f"[2] system={len(asm['system'])}B slot={args.slot} model={args.model}")

    # 4. 执行
    turns = args.turns or runner.guard_budget(args.task)
    retention = CP.signals_from(
        conn, "",
        base_protected_tokens=int(_cfg.get(
            "context_protected_tokens", ctxmod.DEFAULT_PROTECTED_TOKENS)))
    res = runner.drive(root=root, task=args.task, ir=ir, mandate=mandate, slot=args.slot,
                       call=lambda s, u, m: llm.call(args.model, s.encode(), u + HINT, m),
                       test_path=test_path, model=args.model, max_turns=turns, dry_run=False,
                       retention=retention)
    kinds = ",".join(t.kind for t in res.turns) or "-"
    log(f"[3] turns={len(res.turns)}/{turns} [{kinds}] fmt_err={res.fmt_errors} "
        f"abort={res.aborted or '-'}")
    log(f"[4] verify {res.verify}")


    # 5. 记账
    ledger.record_run(conn, intent=ir["intent"], mandate_id=mandate["id"],
                      tokens_in=res.tokens_in, tokens_out=res.tokens_out,
                      verify=res.verify, note=args.task[:60],
                      slot=args.slot, model=args.model, kind="exec")
    node = test_path
    prev = conn.execute("SELECT verdict FROM tests WHERE node=? ORDER BY id DESC LIMIT 1",
                        (node,)).fetchone()
    ledger.record_test(conn, node, res.verify,
                       informative=prev is None or prev["verdict"] != res.verify,
                       code_hash=res.code_hash)
    store.bump(conn)

    # 4b. 独立审查（T14）：只读证据，不看模型自陈。
    # **必须在 record_test 之后**——第一版放在前面，tests 表还没本次记录，
    # E2 恒判「声称 PASS 但没测试记录」，等于审查自己在制造假警报。
    pre_ts = int(time.time()) - 2
    changed = [p for p in paths if (root / p).is_file()]
    report = insp.inspect(root, conn, claimed=res.verify, changed_files=changed,
                          test_node=test_path, mandate=mandate, since_ts=pre_ts)
    log(f"[4c] inspect {report.line()}")
    for r in report.reasons:
        log(f"     · {r}")

    # 6. 断言账本（证据 hash 绑定，重跑免验）
    cid = C.append(conn, args.task[:60], kind="behavior",
                   ev=C.Evidence("test", paths, node=test_path),
                   root=root, ttl_steps=8,
                   status=C.BACKED if res.verify.startswith("PASS") else None)
    log(f"[5] claim {cid} → {C.count(conn, C.BACKED)} BACKED / {C.count(conn, C.STALE)} STALE")

    out = {
        "task": args.task,
        "root": str(root),
        "paths": paths,
        "test": test_path,
        "model": args.model,
        "pass": res.verify.startswith("PASS"),
        "verify": res.verify,
        "turns": len(res.turns),
        "turns_allowed": turns,
        "kinds": [t.kind for t in res.turns],
        "fmt_errors": res.fmt_errors,
        "aborted": res.aborted,
        "tokens_in": res.tokens_in,
        "tokens_out": res.tokens_out,
        "turn_tokens": list(res.turn_tokens),
        "wall_sec": round(time.time() - t0, 1),
        "claim": cid,
        "inspect": {"action": report.action, "score": report.score,
                    "checks": report.checks, "reasons": report.reasons},
    }
    if args.json:
        print(json.dumps(out, ensure_ascii=False, indent=1))
    else:
        log(f"\n{'PASS' if out['pass'] else 'FAIL'}  {out['verify']}  "
            f"{out['turns']} 轮 / {out['wall_sec']}s / {out['tokens_out']} token 出")
    conn.close()
    return 0 if out["pass"] else 1


if __name__ == "__main__":
    sys.exit(main())
