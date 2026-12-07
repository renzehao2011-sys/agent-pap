"""Heavy 线的批量评测：拿一组参数跑金标集，算出通过率与成本。

## 它解决什么

Light 线有一条金标（`golden/run.py`，一次一条、五步记录）。要调参就得
**反复跑很多次、跨很多条**，还要能比较。那是 Heavy 的事。

## 和 Light 的边界

这个模块**读** Light 的东西（金标 JSON、`pap.runner`、`pap.llm`），
不修改它们。Light 线不知道 Heavy 存在。

## 两条路

    # 1) 只算形状，不调模型（零成本，用来查参数是否真的改变了什么）
    python3 -m heavy.eval.batch --dry

    # 2) 真跑（要 API key，成本按次数算）
    python3 -m heavy.eval.batch --n 2 --reps 3

## 判据

不是「通过率越高越好」——高到 100% 就没法区分参数了（D16 的教训）。
报告里同时给：

    p1    通过数 / 总数
    轮次  中位数与极差
    成本  总 token
    可区分性  不同参数组的通过率是否真的不同
"""
from __future__ import annotations

import json
import pathlib
import statistics
import sys
import tempfile
import shutil
import time

ROOT = pathlib.Path(__file__).resolve().parent.parent.parent
if not (ROOT / "pap").exists():
    ROOT = pathlib.Path("/root/workspace/agent-pap")
sys.path.insert(0, str(ROOT))

from pap import compiler, config, llm, runner, store  # noqa: E402

#: 降级契约（docs/TWO_LINES.md §11）：Light 线没装 Heavy 时怎么拿到同样的能力。
LIGHT_FALLBACK = {
    "impl": "golden/run.py",
    "semantics": "equivalent",
    "note": "单条金标跑一次、五步记录。接口语义相同（都是「跑金标拿结果」），"
            "差别只在批量与聚合 —— 批量可以多跑几条再手算，等价。",
}

CASES = ROOT / "golden" / "cases"
HINT = (
    "\n\n# 输出格式（必须遵守）\n每一轮回复必须以 `=== META ===` 开头，"
    "按三区给：META / DELTA / NOTE；代码块放在 NOTE 之后。\n"
    "# 改源码的写法\nDELTA 写 `- mut: <路径>#/函数名`，代码块只放那一个函数的完整源码。\n"
    "# 只改 docstring 时：写 `- mut: <路径>#/函数名.__doc__`，代码块里只放 docstring 字符串。\n"
    "# 路径\n路径必须逐字照抄任务里给出的那个，不要自己拼。\n"
)


def load_cases(limit: int | None = None) -> list[dict]:
    out = []
    for f in sorted(CASES.glob("*.json")):
        out.append(json.loads(f.read_text(encoding="utf-8")))
        if limit and len(out) >= limit:
            break
    return out


def shape_only(case: dict) -> dict:
    """不调模型，只算这条金标的形状。"""
    base = case["base"]
    total_lines = sum(v.count("\n") for v in base.values())
    return {
        "id": case["id"],
        "level": case.get("level", "?"),
        "files": len(base),
        "lines": total_lines,
        "task_len": len(case["task"]),
    }


def run_one(case: dict, model: str, reps: int) -> dict:
    """真跑一条金标 reps 次。"""
    passes = 0
    turns = []
    tokens = 0
    aborts: dict[str, int] = {}
    for _ in range(reps):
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
                "sys.path.insert(0, str(pathlib.Path(__file__).parent))\n",
                encoding="utf-8")
            ir = compiler.compile_intent(case["task"])
            mandate = dict(ir["mandate"])
            mandate["intent"] = ir["intent"]
            res = runner.drive(
                root=d, task=case["task"], ir=ir, mandate=mandate, slot="v_project",
                call=lambda s, u, m: llm.call(model, s.encode(), u + HINT, m),
                test_path="tests/test_case.py", model=model,
                max_turns=runner.guard_budget(case["task"]), dry_run=False)
            if res.verify.startswith("PASS"):
                passes += 1
            turns.append(len(res.turns))
            tokens += sum(res.turn_tokens)
            if res.aborted:
                aborts[res.aborted] = aborts.get(res.aborted, 0) + 1
        finally:
            shutil.rmtree(d, ignore_errors=True)
    return {
        "id": case["id"], "reps": reps, "pass": passes,
        "turns_median": statistics.median(turns) if turns else 0,
        "turns_range": (min(turns), max(turns)) if turns else (0, 0),
        "tokens": tokens, "aborts": aborts,
    }


def report(rows: list[dict]) -> str:
    if not rows:
        return "没有数据"
    n = sum(r["reps"] for r in rows)
    p = sum(r["pass"] for r in rows)
    lines = [
        f"金标 {len(rows)} 条，共跑 {n} 次",
        f"  通过 {p}/{n} = {p / n:.0%}",
        "",
        f"  {'金标':<20}{'通过':<8}{'轮次中位':<10}{'极差':<10}中止",
    ]
    for r in rows:
        ab = ",".join(f"{k}×{v}" for k, v in r["aborts"].items()) or "-"
        lo, hi = r["turns_range"]
        lines.append(f"  {r['id']:<20}{r['pass']}/{r['reps']:<6}"
                     f"{r['turns_median']:<10.0f}{f'{lo}-{hi}':<10}{ab}")
    # 可区分性：全过或全挂都标出来
    all_pass = [r["id"] for r in rows if r["pass"] == r["reps"]]
    all_fail = [r["id"] for r in rows if r["pass"] == 0]
    lines.append("")
    if len(all_pass) == len(rows):
        lines.append("  ⚠ 全部通过 —— 这组参数无法与其他配置区分（D16 的教训）")
    elif len(all_fail) == len(rows):
        lines.append("  ⚠ 全部失败 —— 可能是参数有害，也可能是任务本身坏了")
    else:
        lines.append(f"  可区分：{len(all_pass)} 条全过、{len(all_fail)} 条全挂、"
                     f"{len(rows)-len(all_pass)-len(all_fail)} 条有波动")
    return "\n".join(lines)


def main() -> int:
    args = sys.argv[1:]
    dry = "--dry" in args
    reps = 1
    for i, a in enumerate(args):
        if a == "--reps" and i + 1 < len(args):
            reps = int(args[i + 1])
    n = None
    for i, a in enumerate(args):
        if a == "--n" and i + 1 < len(args):
            n = int(args[i + 1])

    cases = load_cases(n)
    if dry:
        rows = [shape_only(c) for c in cases]
        print(f"金标 {len(rows)} 条：")
        for r in rows:
            print(f"  {r['id']:<22}{r['level']}  {r['files']} 文件 {r['lines']:>4} 行  "
                  f"任务 {r['task_len']} 字")
        print(f"\n合计 {sum(r['lines'] for r in rows)} 行，中位 "
              f"{statistics.median([r['lines'] for r in rows]):.0f} 行")
        return 0

    model = "deepseek-flash"
    rows = []
    t0 = time.time()
    for i, c in enumerate(cases, 1):
        print(f"[{i}/{len(cases)}] {c['id']} ...", end=" ", flush=True)
        r = run_one(c, model, reps)
        rows.append(r)
        print(f"{r['pass']}/{r['reps']}")
    print("\n" + report(rows))
    print(f"\n耗时 {time.time() - t0:.0f}s")

    out = ROOT / "experiments" / "out" / "heavy_eval.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps({"rows": rows, "reps": reps,
                               "params": config.load()[0]},
                              ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"结果：{out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
