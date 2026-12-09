"""D20：`observe` 上限标定 —— 2 次够不够。

## 问题

D22 局部指标面板实测：**实际想要 observe 2.3 次/运行**，而硬上限是 2。
撞上限的部分被记成 `observe_refused`，所以 2.3 是「想要」不是「得到」。

g21（179 行、`after_coupon` 出现 10 次）的失败轨迹里反复出现
`observe×3 → observe_refused → no_code`。

## 判据

cap=2 vs cap=4，通过率差 > 20 个百分点 → 上限不够，调高。
差 < 5 个百分点 → 上限够，维持 2（多给只会让模型多观察、少动手）。

    python3 experiments/d20_observe_cap.py                # 5 条 × 2 配置 × 6 次
    python3 experiments/d20_observe_cap.py g21_bigfile_tax 6   # 快速验证
"""
from __future__ import annotations

import json
import os
import pathlib
import shutil
import sys
import tempfile
import time

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from pap import compiler, config, ledger, llm, runner, store  # noqa: E402

CASES = ROOT / "golden" / "cases"
OUT = ROOT / "experiments" / "out" / "d20_observe_cap.json"
MODEL = "deepseek-flash"

HINT = ("\n\n# 输出格式（必须遵守）\n每一轮回复必须以 `=== META ===` 开头，"
        "按三区给：META / DELTA / NOTE；代码块放在 NOTE 之后。\n"
        "# 改源码的写法\nDELTA 写 `- mut: <路径>#/函数名`，代码块只放那一个函数的完整源码。\n"
        "# 只改 docstring 时：写 `- mut: <路径>#/函数名.__doc__`，代码块里只放 docstring 字符串。\n"
        "# 路径\n路径必须逐字照抄任务里给出的那个，不要自己拼。\n")

DEFAULT_IDS = ["g21_bigfile_tax", "g22_access_log", "g23_task_queue", "g05_t3_cap", "g01_threshold"]
CAPS = (2, 4)


def run_one(case: dict, conn, cap: int) -> dict:
    d = pathlib.Path(tempfile.mkdtemp())
    try:
        for rel, body in case["base"].items():
            p = d / rel
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(body, encoding="utf-8")
        (d / "tests").mkdir(exist_ok=True)
        (d / "tests/test_case.py").write_text(case["test"], encoding="utf-8")
        (d / "conftest.py").write_text(
            "import sys, pathlib\n"
            "sys.path.insert(0, str(pathlib.Path(__file__).parent / 'src'))\n"
            "sys.path.insert(0, str(pathlib.Path(__file__).parent))\n", encoding="utf-8")

        ir = compiler.compile_intent(case["task"])
        mandate = dict(ir["mandate"])
        mandate["intent"] = ir["intent"]
        t0 = time.time()
        res = runner.drive(root=d, task=case["task"], ir=ir, mandate=mandate, slot="v_project",
                           call=lambda s, u, m: llm.call(MODEL, s.encode(), u + HINT, m),
                           test_path="tests/test_case.py", model=MODEL,
                           max_turns=runner.guard_budget(case["task"]), dry_run=False)
        kinds = [t.kind for t in res.turns]
        rec = {
            "id": case["id"], "cap": cap,
            "pass": res.verify.startswith("PASS"), "verify": res.verify,
            "turns": len(res.turns), "kinds": kinds,
            "observe": kinds.count("observe"),
            "refused": kinds.count("observe_refused"),
            "fmt_errors": res.fmt_errors, "aborted": res.aborted or "",
            "turn_tokens": list(res.turn_tokens),
            "wall_sec": round(time.time() - t0, 1),
        }
        node = f"tests/test_{case['id']}"
        prev = conn.execute("SELECT verdict FROM tests WHERE node=? ORDER BY id DESC LIMIT 1",
                            (node,)).fetchone()
        ledger.record_test(conn, node, res.verify,
                           informative=prev is None or prev["verdict"] != res.verify)
        ledger.record_run(conn, intent=ir["intent"], mandate_id=mandate["id"],
                          tokens_in=res.tokens_in, tokens_out=res.tokens_out,
                          verify=res.verify, note=f"D20 cap={cap} {case['id']}"[:60],
                          slot="v_project", model=MODEL, kind="golden")
        store.bump(conn)
        return rec
    finally:
        shutil.rmtree(d, ignore_errors=True)


def main() -> None:
    args = [a for a in sys.argv[1:] if a.startswith("g")]
    reps = int(sys.argv[-1]) if sys.argv[-1].isdigit() else 6
    ids = args or DEFAULT_IDS

    conn = store.connect(ROOT / "app.db")
    rows = []
    for cap in CAPS:
        # 用临时 param 文件，不污染项目配置
        pf = ROOT / f".d20_cap{cap}.json"
        pf.write_text(json.dumps({"_meta": {"light_version": __import__("pap").__version__},
                                  "observe_repeat": cap}), encoding="utf-8")
        os.environ["PAP_CONFIG"] = str(pf)
        config.reload()
        print(f"\n── observe 上限 = {cap} ──", flush=True)
        try:
            for cid in ids:
                f = CASES / f"{cid}.json"
                if not f.exists():
                    cand = list(CASES.glob(f"{cid}*.json"))
                    if not cand:
                        print(f"  {cid}: 找不到")
                        continue
                    f = cand[0]
                case = json.loads(f.read_text(encoding="utf-8"))
                for i in range(reps):
                    r = run_one(case, conn, cap)
                    rows.append(r)
                    print(f"  {r['id']:<18} #{i+1} {'PASS' if r['pass'] else 'FAIL'} "
                          f"obs={r['observe']} refused={r['refused']} turns={r['turns']:<2} "
                          f"{r['wall_sec']:>5.0f}s {r['aborted']}", flush=True)
        finally:
            os.environ.pop("PAP_CONFIG", None)
            config.reload()
            pf.unlink(missing_ok=True)

    print("\n── 汇总 ──")
    summary = {}
    for cap in CAPS:
        sel = [r for r in rows if r["cap"] == cap]
        ok = sum(r["pass"] for r in sel)
        obs = sum(r["observe"] for r in sel)
        ref = sum(r["refused"] for r in sel)
        summary[cap] = {"n": len(sel), "pass": ok, "observe": obs, "refused": ref}
        print(f"  cap={cap}  {ok}/{len(sel)} PASS  observe {obs} 次  refused {ref} 次")

    a, b = summary[CAPS[0]], summary[CAPS[1]]
    if a["n"] and b["n"]:
        gap = (b["pass"] - a["pass"]) / a["n"] * 100
        print(f"\n  通过率差 {gap:+.0f} 个百分点（cap {CAPS[0]} → {CAPS[1]}）")
        if gap > 20:
            print("  ⇒ 上限不够，应调高")
        elif abs(gap) < 5:
            print("  ⇒ 上限够，维持 2（多给只会让模型多观察少动手）")
        else:
            print("  ⇒ 差异中等，需更多样本")
        print(f"  observe_refused 从 {a['refused']} 降到 {b['refused']}"
              if b["refused"] < a["refused"] else
              f"  observe_refused 未减少（{a['refused']} → {b['refused']}）")

    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps({"caps": list(CAPS), "reps": reps,
                               "summary": {str(k): v for k, v in summary.items()},
                               "rows": rows}, ensure_ascii=False, indent=1), encoding="utf-8")

    # S3：写一行实验日志（commit / eval_version 自动带，seed 如实标 none）
    try:
        from tools.exp_log import record as _rec
        _rec(profile="light", layer="L2", param={}, seed=None,
             metric={"caps": len(CAPS), "reps": reps}, note="observe_repeat 标定")
    except Exception as _e:
        print(f"  ⚠ 实验日志未写入：{_e}")
    print(f"\n结果：{OUT}")


if __name__ == "__main__":
    main()
