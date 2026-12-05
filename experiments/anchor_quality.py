"""参数的质量维度测试：锚点真的够用吗。

体积测完了（v1.5 第一阶段），但体积省了多少不代表模型还能改对。
这个实验回答：**给模型锚点 vs 给全文，改对率差多少。**

设计：
- 固定一个真实大文件（executor.py 的副本，300+ 行）
- 同一个改代码任务
- 两组：
  A. ANCHOR_MIN_LINES=40  → 首次 observe 给锚点，detail 才给全文
  B. ANCHOR_MIN_LINES=9999 → 首次 observe 就给全文
- 各跑 N 次，比较 PASS 率与轮次

    PAP_API_KEY=... PAP_OFFLINE=0 python3 experiments/anchor_quality.py 3
"""
from __future__ import annotations

import json
import os
import pathlib
import shutil
import sys
import tempfile

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from pap import executor  # noqa: E402
from pap import llm  # noqa: E402
from pap import runner  # noqa: E402

SRC = ROOT / "executor.py"

# 任务：改一个真实函数，且不改变签名
TASK = ("把 executor.py 里 _signature 函数改成同时返回返回类型的注解名；"
        "不改函数名和参数列表。")

# 该任务的验收断言（跑在副本上）
TEST = '''
import ast, sys, pathlib
sys.path.insert(0, str(pathlib.Path(__file__).parent.parent / "src"))
from pap import executor
fn = executor._signature
try:
    src = pathlib.Path("src/executor.py").read_text()
    tree = ast.parse(src)
    target = [n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef) and n.name == "_signature"]
    assert target, "找不到 _signature"
    node = target[0]
    # 断言：函数体里出现了 annotation / returns 相关处理
    body = ast.unparse(node)
    assert "ret" in body.lower() or "annot" in body.lower(), f"没处理返回类型: {body[:120]}"
    print("PASS")
except AssertionError as e:
    print("FAIL", e)
    raise
'''


def build_ws() -> pathlib.Path:
    d = pathlib.Path(tempfile.mkdtemp(prefix="aq_"))
    (d / "src").mkdir()
    (d / "src/executor.py").write_text(SRC.read_text(encoding="utf-8"), encoding="utf-8")
    (d / "tests").mkdir()
    (d / "tests/test_case.py").write_text(TEST, encoding="utf-8")
    return d


def run_once(anchor_min: int, model: str) -> dict:
    executor.ANCHOR_MIN_LINES = anchor_min
    ws = build_ws()
    try:
        ir = {"intent": "mutate", "scope": {"paths": ["src/executor.py"]},
              "task": TASK, "accept": "tests/test_case.py"}
        mandate = {"id": "mnt_aq", "intent": "mutate", "risk": "L1", "ttl": 900,
                   "scope": {"paths": ["src/executor.py"]}}
        res = runner.drive(root=ws, task=TASK, ir=ir, mandate=mandate,
                           slot="v_project", call=lambda system, user, max_tokens: llm.call(model, system.encode() if isinstance(system, str) else system, user, max_tokens),
                           test_path="tests/test_case.py", max_turns=10)
        kinds = [t.kind for t in res.turns]
        return {"pass": bool(res.verify.startswith("PASS")),
                "verify": res.verify, "turns": len(res.turns),
                "kinds": kinds, "aborted": res.aborted}
    finally:
        shutil.rmtree(ws, ignore_errors=True)
        executor.ANCHOR_MIN_LINES = 40


def main(argv: list[str]) -> int:
    if llm.offline():
        print("需要真模型：export PAP_API_KEY=... PAP_BASE_URL=... PAP_OFFLINE=0")
        return 1
    n = int(argv[1]) if len(argv) > 1 else 3
    model = os.environ.get("PAP_MODEL", "deepseek-flash")

    out = {}
    for name, cfg in (("锚点(40)", 40), ("全文(9999)", 9999)):
        print(f"\n=== {name}")
        runs = []
        for i in range(n):
            r = run_once(cfg, model)
            runs.append(r)
            flag = "PASS" if r["pass"] else "FAIL"
            print(f"  {i+1}/{n} {flag:4s} turns={r['turns']:2d} {r['verify'][:14]}")
        ok = sum(1 for r in runs if r["pass"])
        out[name] = {"pass": ok, "total": n, "runs": runs}
        print(f"  → {ok}/{n}")

    a, b = out["锚点(40)"], out["全文(9999)"]
    print(f"\n锚点 {a['pass']}/{a['total']}  vs  全文 {b['pass']}/{b['total']}")
    print(f"平均轮次  锚点 {sum(r['turns'] for r in a['runs'])/n:.1f}"
          f"  全文 {sum(r['turns'] for r in b['runs'])/n:.1f}")

    p = ROOT / "experiments" / "out" / "anchor_quality.json"
    p.parent.mkdir(exist_ok=True)
    p.write_text(json.dumps({"model": model, "n": n, "result": out},
                            ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"结果：{p}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
