"""D9：system 段组合扫描。

之前只能从 6 个预置槽里选（71–141B 的手写配方），调不了「控制律多长」。
`build_system(sections=..., overrides=...)` 之后可以按段调。

两种跑法：

    python3 experiments/section_sweep.py            # 只算字节矩阵，不调模型
    python3 experiments/section_sweep.py --model    # 接真模型测产出率

判据不是「找到最短的」，而是「知道每段去掉会怎样」。
"""
from __future__ import annotations

import hashlib
import json
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from pap import build_system as B          # noqa: E402

OUT = ROOT / "experiments" / "out"
OUT.mkdir(parents=True, exist_ok=True)

#: (名字, 说明, build_system 关键字参数)
#: 基准槽 v_project 的默认段 = control_law + slot + envelope + tools（无 context_pack）。
#: 所以这里只做「减」不「换」——想测 context_pack 用 v_rich，另开一组。
CONFIGS: list[tuple[str, str, dict]] = [
    ("full", "全段（默认）", {}),
    ("no_tools", "去 TOOLS", {"sections": ("control_law", "slot", "envelope")}),
    ("no_env", "去 ENVELOPE", {"sections": ("control_law", "slot", "tools")}),
    ("no_env_no_tools", "去 ENVELOPE + TOOLS", {"sections": ("control_law", "slot")}),
    ("law_only", "只剩控制律", {"sections": ("control_law",)}),
    ("slot_only", "只剩槽", {"sections": ("slot",)}),
    ("no_law", "去控制律（留其余）", {"sections": ("slot", "envelope", "tools")}),
]

#: 控制律长度梯度（按行切，取前 N 行）
LAW_STEPS = (4, 3, 2, 1)

#: 用的基准槽
BASE_SLOT = "v_project"
#: 带 context_pack 的槽，单独看这一段
CTX_SLOT = "v_rich"


def shape_row(name: str, note: str, kw: dict) -> dict:
    sys_bytes = B.build_system(BASE_SLOT, **kw)
    return {
        "config": name,
        "note": note,
        "bytes": len(sys_bytes),
        "lines": sys_bytes.decode("utf-8").count("\n"),
        "sha12": hashlib.sha256(sys_bytes).hexdigest()[:12],
    }


def law_ladder() -> list[dict]:
    """控制律按行递减：找出「哪一句真正在起作用」。"""
    proto = B.load_protocol()
    all_lines = [ln for ln in proto["control_law"].splitlines() if ln.strip()]
    rows = []
    for k in LAW_STEPS:
        if k > len(all_lines):
            continue
        body = "\n".join(all_lines[:k])
        data = B.build_system(BASE_SLOT, overrides={"control_law": body})
        rows.append({
            "keep_lines": k,
            "bytes": len(data),
            "delta_vs_full": None,      # 下面补
            "text": body,
        })
    full = len(B.build_system(BASE_SLOT))
    for r in rows:
        r["delta_vs_full"] = r["bytes"] - full
    return rows


def print_matrix() -> None:
    print(f"=== 段组合矩阵（基准槽 {BASE_SLOT}，共 {len(CONFIGS)} 组）\n")
    base = None
    for name, note, kw in CONFIGS:
        r = shape_row(name, note, kw)
        if base is None:
            base = r["bytes"]
        delta = r["bytes"] - base
        print(f"  {name:<18} {r['bytes']:>5}B  {delta:>+5}B  {r['lines']:>3}行  {note}")

    print(f"\n=== 控制律行数梯度（原始 {len([l for l in B.load_protocol()['control_law'].splitlines() if l.strip()])} 行）\n")
    for r in law_ladder():
        print(f"  保留 {r['keep_lines']} 行  {r['bytes']:>5}B  {r['delta_vs_full']:>+5}B")

    print(f"\n=== context_pack 单测（{CTX_SLOT}，这一段只在富槽出现）\n")
    rich_full = len(B.build_system(CTX_SLOT))
    rich_noctx = len(B.build_system(CTX_SLOT, sections=("control_law", "slot", "envelope", "tools")))
    print(f"  {CTX_SLOT} 全段        {rich_full:>5}B")
    print(f"  {CTX_SLOT} 去 context  {rich_noctx:>5}B  {rich_noctx - rich_full:>+5}B")

    print(f"\n=== 各段占比（{BASE_SLOT}）\n")
    for r in B.system_sections(BASE_SLOT):
        flag = "✓" if r["included"] else "·"
        print(f"  {flag} {r['section']:<14} {r['bytes']:>5}B  {r['share']:>6.1%}")


def run_model(n: int = 3) -> dict:
    """接真模型跑金标，看段组合对产出率的影响。"""
    from pap import runner
    from golden import run as golden_run   # noqa: F401  只为确认路径存在

    cases = ["g21_bigfile_tax", "g12_round_half_up", "g19_t4_limit3"]
    results = []
    for name, note, kw in CONFIGS:
        print(f"\n--- {name}（{note}）", flush=True)
        row = {"config": name, "note": note, "bytes": len(B.build_system(BASE_SLOT, **kw)), "runs": []}
        for cid in cases:
            f = ROOT / "golden" / "cases" / f"{cid}.json"
            case = json.load(open(f))
            for i in range(n):
                try:
                    r = runner.drive(case, model="deepseek-flash", slot=BASE_SLOT,
                                     max_turns=8, system_kw=kw)
                    ok = bool(r.get("pass"))
                except TypeError:
                    # runner 还不认 system_kw：退回默认路径，标记为未生效
                    ok = None
                except Exception as e:                    # noqa: BLE001
                    ok = f"ERR:{type(e).__name__}"
                row["runs"].append({"case": cid, "i": i, "pass": ok})
                print(f"    {cid} #{i+1}: {ok}", flush=True)
        passed = sum(1 for x in row["runs"] if x["pass"] is True)
        row["p1"] = f"{passed}/{len(row['runs'])}"
        results.append(row)
    return {"base_slot": BASE_SLOT, "results": results}


def selfcheck() -> int:
    """ERR-018 的自检：所有「减法组」必须真的比全段短。

    这个实验的立论是「逐段切除，看每段的贡献」。如果某个减法组算出来
    不比 full 短，那它不是减法，是加法 —— 整张矩阵的读数都会错。

    历史教训（ERR-018）：这里曾有个 bug 把 `total - discount` 写成 `total + discount`，
    数字看起来正常（都是正数），但方向反了。所以自检不能只看「有没有数」，
    要看「数字之间的关系对不对」。
    """
    rows = []
    for name, note, kw in CONFIGS:
        rows.append(shape_row(name, note, kw))
    by = {r["config"]: r for r in rows}
    full = by.get("full")
    if not full:
        print("  ✗ 没有 full 基准组")
        return 1

    bad = []
    for r in rows:
        if r["config"] == "full":
            continue
        if r["bytes"] >= full["bytes"]:
            bad.append(f"{r['config']}: {r['bytes']}B 不比 full 的 {full['bytes']}B 短")
        if r["lines"] >= full["lines"] and r["config"] != "no_law":
            # no_law 去的是控制律但可能加回其它，单独放宽
            bad.append(f"{r['config']}: {r['lines']} 行不 full 的 {full['lines']} 行少")

    ladder = law_ladder()
    prev = None
    for row in ladder:
        if prev is not None and row["bytes"] >= prev["bytes"]:
            bad.append(f"控制律阶梯 {row['keep_lines']} 行不比 {prev['keep_lines']} 行短")
        prev = row

    if bad:
        for b in bad:
            print(f"  ✗ {b}")
        return 1
    print(f"  自检通过：{len(rows)-1} 个减法组全部短于 full（{full['bytes']}B），"
          f"控制律 {len(ladder)} 级单调递减")
    return 0


def main() -> None:
    if "--selfcheck" in sys.argv:
        sys.exit(selfcheck())
    print_matrix()
    if "--model" in sys.argv:
        # ERR-018：接真模型之前先验形状，否则可能拿一张方向反了的矩阵去调模型
        rc = selfcheck()
        if rc != 0:
            print("\n自检不过，不接模型（矩阵方向可能有错）")
            sys.exit(rc)
        print("\n\n=== 接真模型（成本较高）===")
        data = run_model()
        (OUT / "section_sweep.json").write_text(
            json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")

    # S3：写一行实验日志（commit / eval_version 自动带，seed 如实标 none）
    try:
        from tools.exp_log import record as _rec
        _rec(profile="light", layer="L0", param={}, seed=None,
             metric={"rows": len(data.get("results", []))}, note="system 段组合扫描")
    except Exception as _e:
        print(f"  ⚠ 实验日志未写入：{_e}")
        print(f"\n结果：{OUT / 'section_sweep.json'}")


if __name__ == "__main__":
    main()
