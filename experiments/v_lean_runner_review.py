"""v_lean_runner_review.py —— 当前 runner+HINT 路径下的 v_lean 复核。

T29 的核心疑点：R5 的 `fix_probe`/`crossdomain` 是单轮裸调用，而且
`fix_probe` 的 V3 实际是 705B 的 v_simple 控制律+槽，不是当前 686B 的
v_lean；提前引用的「686B 3/3」没有对应条件。这里按当前 runner 路径重测。

预注册（跑前固定，不改）：
- 模型 deepseek-flash，预算 5000，单次最多 6 轮，`ab._call` 温度 0。
- 任务：`step_run.SPECS` 的 3 个数值工具任务，每条件每任务 5 次重复。
- 四条件（唯一变量是 system 槽与调用方 HINT）：
  * `lean_hint`：v_lean + `run_task.HINT` —— 当前 T15/run_task 生产路径
  * `simple_hint`：v_simple + 同一 HINT —— 同 HINT 下只看 system 差异
  * `simple_plain`：v_simple 自带 ENVELOPE/TOOLS，不加 HINT —— 自然配方对照
  * `lean_plain`：v_lean 不加 HINT —— 诊断默认槽是否依赖调用方补信封
- 判据：报告四条件的 PASS（分母 15）、格式错误、轮次与 token；主对照看
  `lean_hint` 对 `simple_hint`，差距不足以判定方向时必须写不确定，不改默认槽。
- 旧结果不覆盖；写 `experiments/results/v_lean_runner_review.json`。
"""
from __future__ import annotations

import json
import pathlib
import shutil
import sys
import tempfile
import time

_ROOT = pathlib.Path(__file__).resolve().parent.parent
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))
_EXP = pathlib.Path(__file__).resolve().parent
if str(_EXP) not in sys.path:
    sys.path.insert(0, str(_EXP))

import ab
from pap import build_system as bs
from pap import run_task as RT
from pap import runner
from pap import step_run as S

ROOT = pathlib.Path(__file__).resolve().parent.parent
MODEL = "deepseek-flash"
BUDGET = 5000
REPEATS = 5
MAX_TURNS = 6
CONDITIONS = (
    ("lean_hint", "v_lean", True),
    ("simple_hint", "v_simple", True),
    ("simple_plain", "v_simple", False),
    ("lean_plain", "v_lean", False),
)


def _workspace(spec: dict) -> pathlib.Path:
    d = pathlib.Path(tempfile.mkdtemp(prefix="pap-vlean-"))
    (d / "src").mkdir()
    (d / "tests").mkdir()
    (d / "src" / spec["file"]).write_text(spec["broken"], encoding="utf-8")
    (d / "conftest.py").write_text(
        "import sys, pathlib\n"
        "sys.path.insert(0, str(pathlib.Path(__file__).parent / 'src'))\n",
        encoding="utf-8")
    (d / "tests" / f"test_{spec['file']}").write_text(spec["test"], encoding="utf-8")
    return d


def once(slot: str, hint: bool, spec: dict, run: int, tag: str) -> dict:
    d = _workspace(spec)
    mandate = {
        "id": f"vlean-{tag}-{run}", "issuer": "probe", "risk": "L1",
        "scope": {"paths": [f"src/{spec['file']}"], "net": "deny", "fs": "readwrite"},
        "budget": {"tokens_out": BUDGET, "steps": MAX_TURNS, "wall_sec": 300},
        "ttl_sec": 600,
    }
    ir = {"intent": "modify", "mandate": mandate,
          "scope": {"paths": [f"src/{spec['file']}"]}, "accept": ["x"]}
    suffix = RT.HINT if hint else ""

    def call(system, user, max_tokens):
        r = ab._call(system, user + suffix, max_tokens, MODEL)
        return {"text": r["text"], "tokens_in": r["in"], "tokens_out": r["out"]}

    t0 = time.monotonic()
    try:
        res = runner.drive(
            root=d, task=spec["task"], ir=ir, mandate=mandate, slot=slot,
            call=call, test_path=f"tests/test_{spec['file']}", model=MODEL,
            max_turns=MAX_TURNS, budget=BUDGET)
        row = {
            "cond": tag, "slot": slot, "hint": hint,
            "system_bytes": len(bs.build_system(slot)),
            "task": spec["file"], "run": run,
            "verify": res.verify, "pass": res.verify.startswith("PASS"),
            "turns": [t.kind for t in res.turns],
            "fmt_errors": res.fmt_errors, "aborted": res.aborted,
            "tokens_in": res.tokens_in, "tokens_out": res.tokens_out,
            "elapsed_s": round(time.monotonic() - t0, 1),
        }
    finally:
        shutil.rmtree(d, ignore_errors=True)
    return row


def main() -> int:
    rows = []
    for tag, slot, hint in CONDITIONS:
        for spec in S.SPECS:
            for run in range(1, REPEATS + 1):
                row = once(slot, hint, spec, run, tag)
                rows.append(row)
                print(f"{tag:12s} {spec['file']:10s} #{run} "
                      f"{row['verify'][:24]:24s} fmt={row['fmt_errors']} "
                      f"turns={len(row['turns'])} out={row['tokens_out']}",
                      flush=True)
    print("\n── 汇总（每条件 3 任务 × 5 次 = 15）──")
    for tag, slot, hint in CONDITIONS:
        sel = [r for r in rows if r["cond"] == tag]
        print(f"  {tag:12s} slot={slot:8s} hint={str(hint):5s} "
              f"PASS {sum(r['pass'] for r in sel)}/{len(sel)} "
              f"fmt_err={sum(r['fmt_errors'] for r in sel)} "
              f"调用轮次={sum(len(r['turns']) for r in sel)} "
              f"out={sum(r['tokens_out'] for r in sel)}")
    (ROOT / "experiments" / "results" / "v_lean_runner_review.json").write_text(
        json.dumps({"model": MODEL, "budget": BUDGET, "repeats": REPEATS,
                    "max_turns": MAX_TURNS,
                    "conditions": [{"name": t, "slot": s, "hint": h}
                                   for t, s, h in CONDITIONS],
                    "rows": rows}, ensure_ascii=False, indent=2),
        encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
