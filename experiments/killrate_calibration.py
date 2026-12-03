"""kill rate 阈值的依据：不同强度的断言，kill rate 落在哪。

`tools/mutation_check.py` 里用 `rate < 0.5` 报警，但这个 0.5 从来没有依据。
本实验造四档强度的断言，测它们的 kill rate，看 0.5 是不是合理的分界线。

    python3 experiments/killrate_calibration.py

判据：0.5 应当落在「弱断言」与「合格断言」之间。
若弱断言也 >0.5，说明阈值太松；若合格断言 <0.5，说明太严。
"""
from __future__ import annotations

import json
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tools"))

import mutation_check as MC  # noqa: E402

CASE = ROOT / "golden" / "cases" / "g21_bigfile_tax.json"


# 四档断言：从"几乎不测"到"完整覆盖"
TIERS = {
    "T1 装饰性（只断言类型）": '''
from src.order import settle

def test_exists():
    r = settle([{"price": 100, "qty": 1}], [], "normal")
    assert isinstance(r, dict)
''',
    "T2 单点（只测一个值）": '''
from src.order import tax

def test_one_value():
    assert tax(100) == 8
''',
    "T3 部分（测主路径，不测边界）": '''
from src.order import settle

def test_basic():
    r = settle([{"price": 50, "qty": 2}], [], "normal")
    assert r["subtotal"] == 100
    assert r["tax"] == 8
''',
    "T4 完整（原金标的断言）": None,   # 用 g21 自带的
}


def measure(test_src: str) -> dict:
    from mutation_check import mutate, count_sites, run_case
    case = json.loads(CASE.read_text(encoding="utf-8"))
    kills = total = 0
    for rel, body in case["base"].items():
        for n in range(count_sites(body)):
            m = mutate(body, n)
            if m is None or m == body:
                continue
            total += 1
            src = dict(case["base"]); src[rel] = m
            probe = dict(case); probe["test"] = test_src
            if not run_case(probe, src):
                kills += 1
    return {"kills": kills, "total": total,
            "rate": kills / total if total else 0.0}


def main() -> int:
    base_case = json.loads(CASE.read_text(encoding="utf-8"))
    print(f"样本：{CASE.name}（{base_case['base']['src/order.py'].count(chr(10))} 行）\n")
    print(f"{'断言强度':28s} {'杀死/总数':>12s} {'kill rate':>10s}  {'0.5 会报警?':>11s}")
    print("-" * 72)

    rows = []
    for name, src in TIERS.items():
        use = base_case["test"] if src is None else src
        r = measure(use)
        flag = "⚠ 是" if r["rate"] < 0.5 else "否"
        print(f"{name:28s} {r['kills']:>5d}/{r['total']:<6d} {r['rate']:>9.0%}  {flag:>11s}")
        rows.append({"tier": name, **r})

    out = ROOT / "experiments" / "out" / "killrate_calibration.json"
    out.parent.mkdir(exist_ok=True)
    out.write_text(json.dumps(rows, ensure_ascii=False, indent=1), encoding="utf-8")

    weak = [r for r in rows if r["rate"] < 0.5]
    good = [r for r in rows if r["rate"] >= 0.5]
    print(f"\n0.5 分界：抓住 {len(weak)} 档弱断言，放行 {len(good)} 档")
    print(f"结果：{out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
