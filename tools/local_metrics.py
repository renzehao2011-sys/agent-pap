"""D22：局部指标面板。

## 为什么需要它

`verify PASS/FAIL` 是唯一的端到端信号，金标通过率 96% → 没有区分度 →
任何参数标定都在噪声里做（D16 四次采样 w40 在 6–19% 乱跳就是后果）。

而每次跑其实已经产生了五个中间量，只是从没被聚合过：

  observe 效率     kinds 里 observe 的占比 —— 几次观察才够
  mutate 精度      一次改对 vs 反复改（wrong_func_name / bad_source_retry）
  信封合规率       fmt_errors / turns —— 格式稳定性
  失败码分布       aborted 计数 —— 卡在哪一类
  token 效率       每 PASS 花多少 token

有了这些，「调参」才有可反传的信号。

## 数据来源

`experiments/out/*.json`（bigfile_t12 / d17_budget_sweep 等）。
runs 表只有 tokens_out，没有 turns/fmt_errors —— 这也是它一直只能当账本、
不能当诊断的原因。

    python3 tools/local_metrics.py
    python3 tools/local_metrics.py --by golden      # 按金标分组
"""
from __future__ import annotations

import json
import pathlib
import sys
from collections import Counter

ROOT = pathlib.Path(__file__).resolve().parent.parent
OUT = ROOT / "experiments" / "out"


def load_rows() -> list[dict]:
    """把各实验输出的行合并成统一形状。字段名各家略有出入，做归一化。"""
    rows: list[dict] = []
    for f in sorted(OUT.glob("*.json")):
        try:
            data = json.loads(f.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, OSError):
            continue
        items = data if isinstance(data, list) else data.get("rows") or []
        for r in items:
            if not isinstance(r, dict) or "pass" not in r:
                continue
            kinds = r.get("kinds") or []
            rows.append({
                "src": f.stem,
                "id": r.get("id") or r.get("note") or "?",
                "pass": bool(r["pass"]),
                "turns": int(r.get("turns") or len(kinds) or 0),
                "kinds": kinds,
                "fmt_errors": int(r.get("fmt_errors") or 0),
                "aborted": r.get("aborted") or "",
                "tokens": sum(r.get("turn_tokens") or []),
                "wall": float(r.get("wall_sec") or 0),
            })
    return rows


def pct(a: int, b: int) -> str:
    return f"{a/b*100:.0f}%" if b else "-"


def report(rows: list[dict]) -> None:
    n = len(rows)
    ok = sum(r["pass"] for r in rows)
    print(f"样本：{n} 次运行（{len({r['src'] for r in rows})} 个实验文件）\n")

    # 1. 通过率
    print(f"【通过率】{ok}/{n} = {pct(ok, n)}")

    # 2. observe 效率
    obs = sum(1 for r in rows if "observe" in r["kinds"])
    obs_cnt = sum(r["kinds"].count("observe") for r in rows)
    total_turns = sum(r["turns"] for r in rows) or 1
    print(f"\n【observe 效率】")
    print(f"  有 observe 的运行  {obs}/{n} = {pct(obs, n)}")
    print(f"  observe 占全部轮次  {obs_cnt}/{total_turns} = {pct(obs_cnt, total_turns)}")
    per = obs_cnt / obs if obs else 0
    print(f"  平均观察几次       {per:.1f} 次/运行")

    # 3. mutate 精度
    mut = sum(r["kinds"].count("mutate") for r in rows)
    bad = sum(r["kinds"].count("wrong_func_name") + r["kinds"].count("bad_source_retry")
              for r in rows)
    print(f"\n【mutate 精度】")
    print(f"  mutate 轮次        {mut}")
    print(f"  改错重试           {bad}（wrong_func_name + bad_source_retry）")
    print(f"  重试占比           {pct(bad, mut + bad)}")

    # 4. 信封合规率
    fe = sum(r["fmt_errors"] for r in rows)
    print(f"\n【信封合规率】")
    print(f"  格式错误           {fe} 次 / {total_turns} 轮 = {pct(fe, total_turns)}")
    bad_runs = sum(1 for r in rows if r["fmt_errors"])
    print(f"  出过格式错误的运行  {bad_runs}/{n} = {pct(bad_runs, n)}")

    # 5. 失败码分布
    print(f"\n【失败码分布】（失败 {n-ok} 次）")
    c = Counter(r["aborted"] or ("(无 aborted，测试未过)" if not r["pass"] else "")
                for r in rows if not r["pass"])
    for code, cnt in c.most_common():
        print(f"  {code:<28} {cnt:>3}  {pct(cnt, n-ok)}")

    # 6. token 效率
    if ok:
        print(f"\n【token 效率】")
        print(f"  总输出 token       {sum(r['tokens'] for r in rows)}")
        print(f"  每 PASS 平均       {sum(r['tokens'] for r in rows)/ok:.0f} token")
        print(f"  每轮平均           {sum(r['tokens'] for r in rows)/total_turns:.0f} token")


def by_group(rows: list[dict], key: str) -> None:
    groups: dict[str, list[dict]] = {}
    for r in rows:
        groups.setdefault(str(r[key]), []).append(r)
    print(f"\n── 按 {key} 分组 ──")
    print(f"{'组':<26}{'n':>4}{'PASS':>6}{'轮次':>7}{'fmt错':>7}{'obs':>6}")
    for g, sel in sorted(groups.items()):
        ok = sum(r["pass"] for r in sel)
        turns = sum(r["turns"] for r in sel) / len(sel)
        fe = sum(r["fmt_errors"] for r in sel)
        obs = sum(r["kinds"].count("observe") for r in sel)
        print(f"{g[:26]:<26}{len(sel):>4}{ok:>6}{turns:>7.1f}{fe:>7}{obs:>6}")


def main() -> None:
    rows = load_rows()
    if not rows:
        print(f"没有可用数据：{OUT} 下没有含 pass 字段的实验输出")
        return
    report(rows)
    want = None
    for a in sys.argv[1:]:
        if a.startswith("--by="):
            want = a.split("=", 1)[1]
        elif a == "--by":
            want = "id"
    if want:
        by_group(rows, "id" if want == "golden" else want)


if __name__ == "__main__":
    main()
