"""r1_output_recheck.py —— R1 输出信封/NOTE 封顶的当前复核。

预注册（跑前固定）：
- 模型 deepseek-flash，`ab._call` 温度 0，budget 5000；6 个 coupon 任务 × 5 次。
- A 裸输出：system="你输出代码，不解释。"，user=任务正文。
- B 信封：同 A，但 user 末尾附三区信封模板，要求代码块放在 NOTE 之后、
  NOTE ≤120 字；输出用 `E.parse` 与 `E.check` 实测合规性（不再是自述）。
- 记录 tokens_out 中位、字符数、代码块、PASS；B 另记 parse_ok / check_ok /
  NOTE 长度 / E_UNPARSABLE。判据只看当前实测值，不预设“必须省 token”。
- 输出 experiments/results/r1_output_recheck.json，不覆盖旧 output_ab.json。
"""
from __future__ import annotations

import json
import pathlib
import statistics
import sys

_ROOT = pathlib.Path(__file__).resolve().parent.parent
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))
_EXP = pathlib.Path(__file__).resolve().parent
if str(_EXP) not in sys.path:
    sys.path.insert(0, str(_EXP))

import ab
from pap import envelope as E

ROOT = pathlib.Path(__file__).resolve().parent.parent
MODEL = "deepseek-flash"
BUDGET = 5000
REPEATS = 5
SYSTEM = "你输出代码，不解释。"
ENV_HINT = ("\n\n完成后按下面模板给一份三区信封，代码块放在 NOTE 之后"
            "（代码块不算 NOTE 内容）：\n"
            + E.ENV_SPEC["literal_template"].rstrip()
            + "\nNOTE 不超过 120 字。\n")


def task_text(spec: dict) -> str:
    return ("修改 src/coupon.py 的 stack(price, coupons)。" + spec["spec"] +
            "\n给出 src/coupon.py 的完整新内容。")


def check_envelope(text: str) -> dict:
    out = {"parse_ok": False, "check_ok": False, "note_len": None,
           "error": ""}
    try:
        env = E.parse(text)
        out["parse_ok"] = True
        out["note_len"] = len(env.note)
    except Exception as exc:  # noqa: BLE001 - 记录失败原因
        out["error"] = type(exc).__name__ + ":" + str(exc)[:80]
        return out
    try:
        E.check(text)
        out["check_ok"] = True
    except Exception as exc:  # noqa: BLE001
        out["error"] = type(exc).__name__ + ":" + str(exc)[:80]
    return out


def main() -> int:
    rows = []
    for cond in ("A", "B"):
        for spec in ab.TASKS:
            user = task_text(spec) + (ENV_HINT if cond == "B" else "")
            for run in range(1, REPEATS + 1):
                r = ab._call(SYSTEM, user, BUDGET, MODEL)
                text = r["text"]
                code = ab._extract_code(text)
                ok, why = ab._apply_and_test(spec, code) if code else (False, "empty")
                row = {"cond": cond, "task": spec["id"], "run": run,
                       "tokens_out": r["out"], "chars": len(text),
                       "code": bool(code), "pass": ok, "why": why[:60]}
                if cond == "B":
                    row.update(check_envelope(text))
                rows.append(row)
                extra = (f" parse={row.get('parse_ok')} check={row.get('check_ok')} "
                         f"note={row.get('note_len')}" if cond == "B" else "")
                print(f"{cond} {spec['id']:12s} #{run} "
                      f"out={r['out']:4d} pass={'y' if ok else 'n'}{extra}",
                      flush=True)
    print("\n── R1 汇总（6 任务 × 5 次）──")
    for cond in ("A", "B"):
        sel = [r for r in rows if r["cond"] == cond]
        med = statistics.median(r["tokens_out"] for r in sel)
        print(f"  {cond}: tokens_out 中位 {med:.0f} | PASS {sum(r['pass'] for r in sel)}/{len(sel)} "
              f"| 出码 {sum(r['code'] for r in sel)}/{len(sel)}")
        if cond == "B":
            print(f"     parse_ok {sum(r['parse_ok'] for r in sel)}/{len(sel)}; "
                  f"check_ok {sum(r['check_ok'] for r in sel)}/{len(sel)}; "
                  f"NOTE 中位 {statistics.median(r['note_len'] or 0 for r in sel):.0f}")
    (ROOT / "experiments" / "results" / "r1_output_recheck.json").write_text(
        json.dumps({"model": MODEL, "budget": BUDGET, "repeats": REPEATS,
                    "rows": rows}, ensure_ascii=False, indent=2),
        encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
