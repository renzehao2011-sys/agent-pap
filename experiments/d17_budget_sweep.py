"""D17：`guard_budget` / `MAX_BAD_RETRY` 标定（T8b 重测）。

原来的 T8b 只用了 **2 条**金标（g11/g21）× n=2 —— 21 条里 19 条没参与过，
结论不可用。现在用 5 条 × n=6 重做。

**为什么先测 guard_budget**：42 次金标实测里，g21 失败 6 次有 5 次是
`E_MAX_TURNS`（轮次耗尽），而它只拿到 8 轮、实际用到 8–17 轮。
轮次预算很可能是瓶颈 —— 这个假设可以直接验。

    python3 experiments/d17_budget_sweep.py                    # 全部：5 条 × 2 配置 × 6 次
    python3 experiments/d17_budget_sweep.py g21_bigfile_tax 6  # 先快速验一条

判据（TODO 的 D17）：
    base=6 vs base=10，通过率差 > 20 个百分点 → 轮次是真瓶颈，改默认值
    差 < 5 个百分点 → 轮次不是瓶颈，维持 6（多给轮次只会让失败更慢）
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

from pap import compiler, ledger, llm, runner, store  # noqa: E402

CASES = ROOT / "golden" / "cases"
OUT = ROOT / "experiments" / "out" / "d17_budget_sweep.json"
MODEL = "deepseek-flash"

HINT = ("\n\n# 输出格式（必须遵守）\n每一轮回复必须以 `=== META ===` 开头，"
        "按三区给：META / DELTA / NOTE；代码块放在 NOTE 之后。\n"
        "# 改源码的写法\nDELTA 写 `- mut: <路径>#/函数名`，代码块只放那一个函数的完整源码。\n"
        "# 只改 docstring 时：写 `- mut: <路径>#/函数名.__doc__`，代码块里只放 docstring 字符串，不要 def。\n"
        "# 路径\n路径必须逐字照抄任务里给出的那个，不要自己拼。\n")

DEFAULT_IDS = ["g21_bigfile_tax", "g22_access_log", "g23_task_queue", "g05_t3_cap", "g01_threshold"]
BASES = (6, 10)


def run_one(case: dict, conn) -> dict:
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
        turns_allowed = runner.guard_budget(case["task"])
        t0 = time.time()
        res = runner.drive(root=d, task=case["task"], ir=ir, mandate=mandate, slot="v_project",
                           call=lambda s, u, m: llm.call(MODEL, s.encode(), u + HINT, m),
                           test_path="tests/test_case.py", model=MODEL,
                           max_turns=turns_allowed, dry_run=False)
        rec = {
            "id": case["id"],
            "turns_allowed": turns_allowed,
            "pass": res.verify.startswith("PASS"),
            "verify": res.verify,
            "turns": len(res.turns),
            "aborted": res.aborted or "",
            "fmt_errors": res.fmt_errors,
            "wall_sec": round(time.time() - t0, 1),
            "turn_tokens": list(res.turn_tokens),
        }
        node = f"tests/test_{case['id']}"
        prev = conn.execute("SELECT verdict FROM tests WHERE node=? ORDER BY id DESC LIMIT 1",
                            (node,)).fetchone()
        ledger.record_test(conn, node, res.verify,
                           informative=prev is None or prev["verdict"] != res.verify)
        ledger.record_run(conn, intent=ir["intent"], mandate_id=mandate["id"],
                          tokens_out=res.tokens_out, verify=res.verify,
                          note=f"D17 base={os.environ.get('PAP_GUARD_BASE', '6')} {case['id']}"[:60],
                          slot="v_project", model=MODEL, kind="golden")
        store.bump(conn)
        return rec
    finally:
        shutil.rmtree(d, ignore_errors=True)


def main() -> None:
    args = [a for a in sys.argv[1:] if a.startswith("g")]
    reps = int(sys.argv[-1]) if sys.argv[-1].isdigit() else 6
    ids = args or DEFAULT_IDS
    if reps == 6 and len(sys.argv) > 1 and sys.argv[-1].isdigit() is False:
        reps = 6

    conn = store.connect(ROOT / "app.db")
    rows = []
    for base in BASES:
        os.environ["PAP_GUARD_BASE"] = str(base)
        print(f"\n── guard_budget base={base}（实际给 {base + 2} 轮）──", flush=True)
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
                r = run_one(case, conn)
                r["guard_base"] = base
                rows.append(r)
                mark = "PASS" if r["pass"] else "FAIL"
                print(f"  {r['id']:<18} #{i+1} {mark} turns={r['turns']}/{r['turns_allowed']:<2} "
                      f"{r['wall_sec']:>5.0f}s {r['aborted']}", flush=True)

    print("\n── 汇总 ──")
    summary = {}
    for base in BASES:
        sel = [r for r in rows if r["guard_base"] == base]
        ok = sum(r["pass"] for r in sel)
        maxturn = sum(1 for r in sel if "E_MAX_TURNS" in r["aborted"])
        summary[base] = {"n": len(sel), "pass": ok, "max_turns": maxturn}
        print(f"  base={base:<3} {ok}/{len(sel)} PASS  E_MAX_TURNS={maxturn}")

    a, b = summary[BASES[0]], summary[BASES[1]]
    if a["n"] and b["n"]:
        gap = (b["pass"] - a["pass"]) / a["n"] * 100
        print(f"\n  通过率差 {gap:+.0f} 个百分点（base {BASES[0]} → {BASES[1]}）")
        if gap > 20:
            print("  ⇒ 轮次是真瓶颈，应调高默认值")
        elif abs(gap) < 5:
            print("  ⇒ 轮次不是瓶颈，维持 base=6（多给轮次只会让失败更慢）")
        else:
            print("  ⇒ 差异中等，需更多样本才能判断")

    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps({"bases": list(BASES), "reps": reps, "summary": summary,
                               "rows": rows}, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"\n结果：{OUT}")

    # S3：写一行实验日志（commit / eval_version 自动带，seed 如实标 none）
    try:
        from tools.exp_log import record as _rec
        _rec(profile="light", layer="L2", param={"bases": list(BASES)},
             seed=None, metric={"bases": len(BASES), "reps": reps, "runs": len(rows)},
             note="guard_budget 标定")
    except Exception as _e:
        print(f"  ⚠ 实验日志未写入：{_e}")


if __name__ == "__main__":
    main()
