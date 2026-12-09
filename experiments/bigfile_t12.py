"""T12：大文件金标完成率归因。

问题：≥150 行的金标有 3 条（g21 179 / g22 192 / g23 203），
大文件是不是普遍完不成？如果是，卡在哪一步？

判据（TODO 的 T12）：
    完成率对比（大文件 vs 中小文件）
    若差距 > 40 个百分点 → 大文件是真问题，要机制改造
    否则 → 记为噪声，不改机制

    python3 experiments/bigfile_t12.py                # 全部 3 条 × 3 次
    python3 experiments/bigfile_t12.py g22 2          # 指定条数与轮次
    python3 experiments/bigfile_t12.py g21:12 g05:10  # 每条单独指定次数（D16 用）
    python3 experiments/bigfile_t12.py --interleave g21:12 g01:6 --interleave  # 交织执行

**D16 必须交织执行**：按类型分段跑（先全稳定、后全波动）会让波动集中在
序列两端、中间一大段 informative=0。这时窗口大小只是在改变「窗口里包含
多少波动段」，结论随分段位置漂移，与 window 参数本身无关。
实测：同样的金标，分段跑两次得到 w40=19% 和 w40=6%。

**D16 为什么要按条指定次数**：`test_roi` 的 informative 是「与上次结果不同」。
金标只跑一次时首跑必记 True，ROI 恒高，窗口切在哪都一样。
要标定窗口，必须让同一金标反复跑出 PASS/FAIL 交替 —— 稳定金标贡献 True 段，
波动金标贡献交替段，两者混合后 ROI 才随窗口变化。

**顺带产出两表数据**：每跑一次就写 runs/tests，攒够 20 条后
D16（test_roi 窗口）和 D15（BUDGET 撞限率）才有东西可标定。
"""
from __future__ import annotations

import json
import pathlib
import sys
import tempfile
import time

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from pap import compiler, ledger, llm, runner, store  # noqa: E402

CASES = ROOT / "golden" / "cases"
OUT = ROOT / "experiments" / "out" / "bigfile_t12.json"
MODEL = "deepseek-flash"

HINT = ("\n\n# 输出格式（必须遵守）\n每一轮回复必须以 `=== META ===` 开头，"
        "按三区给：META / DELTA / NOTE；代码块放在 NOTE 之后。\n"
        "# 改源码的写法\nDELTA 写 `- mut: <路径>#/函数名`，代码块只放那一个函数的完整源码。\n"
        "# 只改 docstring 时：写 `- mut: <路径>#/函数名.__doc__`，代码块里只放 docstring 字符串，不要 def。\n"
        "# 路径\n路径必须逐字照抄任务里给出的那个，不要自己拼。\n")

BIG = ["g21_bigfile_tax", "g22_access_log", "g23_task_queue"]


def run_one(case: dict, conn=None) -> dict:
    """跑一条金标，返回五步记录 + 失败归因。

    跑完**记账**（kind="golden"）。原先不记 —— runner.drive 是纯执行，
    账本归调用方，而金标脚本和 golden/run.py 都没记，
    结果 runs/tests 永远是空的，D15/D16 那类「用历史数据标定」永远做不了。
    金标数据单独标 kind，不与生产 exec 混在一起。
    """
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
        if conn is not None:
            tok = getattr(res, "tokens_out", 0) or 0
            hit = getattr(res, "hit_rate", 0.0) or 0.0
            ledger.record_run(conn, intent=ir["intent"], mandate_id=mandate["id"],
                              tokens_out=tok, hit_rate=hit, verify=res.verify,
                              note=case["id"][:60], slot="v_project", model=MODEL,
                              kind="golden")
            # informative 的语义是「这次测试有没有给出新信息」= 结果与上次是否不同。
            # 原先写 startswith("PASS")，那测的是「修好了没」，会让 ROI 恒等于通过率，
            # D16 的窗口标定全部失真。pipeline.py:178 用的就是 first != verdict。
            node = f"tests/test_{case['id']}"
            prev = conn.execute("SELECT verdict FROM tests WHERE node=? ORDER BY id DESC LIMIT 1",
                                (node,)).fetchone()
            informative = prev is None or prev["verdict"] != res.verify
            ledger.record_test(conn, node, res.verify, informative=informative)
            # 必须推进 step，否则所有记录都堆在 step=0，
            # 「最近 window 步」的 ROI 永远只有一个窗口，D16 无从标定。
            store.bump(conn)
        return {
            "id": case["id"],
            "lines": sum(v.count("\n") for v in case["base"].values()),
            "pass": res.verify.startswith("PASS"),
            "verify": res.verify,
            "turns": len(res.turns),
            "kinds": kinds,
            "fmt_errors": res.fmt_errors,
            "turn_tokens": list(res.turn_tokens),   # 单轮 token，D15 的口径
            "aborted": res.aborted or "",
            "big_rewrite": sum(1 for t in res.turns if "BIG_REWRITE" in str(t.detail or "")),
            "wall_sec": round(time.time() - t0, 1),
        }
    finally:
        import shutil
        shutil.rmtree(d, ignore_errors=True)


def attribute(r: dict) -> str:
    """失败归因：机制 / 能力。

    **格式错误是机制问题，不是能力**。模型输出不合信封 → 重试一次 → 仍违规 → 失败，
    这条路径是「信封约束 + 重试策略」的设计问题。第一版把它归成「能力：格式错误」，
    等于把机制缺陷记成模型不行 —— 那是 AI-PAT-001 那个错误。
    """
    if r["pass"]:
        return "-"
    ab = r["aborted"]
    if "E_BIG_REWRITE" in ab or r["big_rewrite"]:
        return "机制：整份重写被拒"
    if "E_MAX_TURNS" in ab:
        return "机制：轮次耗尽"
    if ab.startswith("E_"):
        return f"机制：信封违规 {ab}"
    if r["fmt_errors"]:
        return f"机制：格式错误 {r['fmt_errors']} 次（重试后仍失败）"
    if "unsupported" in r["kinds"]:
        return "机制：act 不受支持"
    return "能力：改完仍失败"


def main() -> None:
    args = [a for a in sys.argv[1:] if a.startswith("g")]
    default_reps = int(sys.argv[-1]) if sys.argv[-1].isdigit() else 3
    # 支持 id:reps；没写冒号的用 default_reps
    plan: list[tuple[str, int]] = []
    for a in args:
        if ":" in a:
            cid, r = a.split(":", 1)
            plan.append((cid, int(r)))
        else:
            plan.append((a, default_reps))
    if not plan:
        plan = [(c, default_reps) for c in BIG]

    # --interleave：把各金标的轮次打散交替，避免波动集中在序列某一端。
    # 这是 D16 能否标定的关键：ROI 的窗口敏感性只该反映数据本身的波动率，
    # 不该反映「我先跑了哪条」。
    if "--interleave" in sys.argv:
        buckets = [(cid, reps, [cid] * reps) for cid, reps in plan]
        merged: list[str] = []
        idx = 0
        while any(b[2][idx:] for b in buckets):
            for cid, reps, seq in buckets:
                if idx < len(seq):
                    merged.append(cid)
            idx += 1
        plan = [(cid, 1) for cid in merged]

    conn = store.connect(ROOT / "app.db")
    rows = []
    for cid, reps in plan:
        f = next((CASES / f"{cid}.json" for _ in [0] if (CASES / f"{cid}.json").exists()), None)
        if not f:
            cand = list(CASES.glob(f"{cid}*.json"))
            if not cand:
                print(f"  {cid}: 找不到")
                continue
            f = cand[0]
        case = json.loads(f.read_text(encoding="utf-8"))
        for i in range(reps):
            r = run_one(case, conn)
            r["cause"] = attribute(r)
            rows.append(r)
            mark = "PASS" if r["pass"] else "FAIL"
            print(f"  {r['id']:<18} #{i+1} {mark} {r['lines']}行 turns={r['turns']:<2} "
                  f"{r['wall_sec']:>5.0f}s  {r['cause']}", flush=True)

    print("\n── 汇总 ──")
    for cid in [c for c, _ in plan]:
        sel = [r for r in rows if r["id"].startswith(cid.split("_")[0])]
        if not sel:
            continue
        ok = sum(r["pass"] for r in sel)
        print(f"  {cid:<18} {sel[0]['lines']:>3}行  {ok}/{len(sel)}  "
              f"平均轮次 {sum(r['turns'] for r in sel)/len(sel):.1f}")

    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(rows, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"\n结果：{OUT}")

    # S3：同时写一行实验日志。JSON 是明细，tsv 是索引 ——
    # 前者给人看，后者给「这个结果属于哪版代码」用。
    try:
        from tools.exp_log import record
        record(profile="light", layer="L2",
               param={"model": MODEL},
               # 真模型调用没有种子可言，如实写 none 而不是编个 0
               seed=None,
               metric={"cases": len({r["id"] for r in rows}),
                       "runs": len(rows),
                       "pass": sum(r["pass"] for r in rows)},
               note="bigfile_t12 大文件金标")
    except Exception as exc:      # 日志写不进去不该让实验本身失败
        print(f"  ⚠ 实验日志未写入：{exc}")


if __name__ == "__main__":
    main()
