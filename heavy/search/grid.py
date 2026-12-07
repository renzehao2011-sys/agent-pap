"""Heavy 线的参数搜索：在参数空间里找一个比默认更好的组合。

## 为什么不引 optuna

`optuna` 做 TPE-BO 很好，但它把「评估函数」当成黑盒**反复调用**。
本项目的评估是**调大模型 API**，一次几秒到几十秒、还要花钱。
贝叶斯优化的前提「评估便宜」在这里不成立 —— 前 20 次采样和随机搜索没区别。

**所以默认用最笨但可控的策略：网格 / 随机 / 贪心消融。**

它们在评估昂贵时反而更对：每条参数的影响单独看，能知道「为什么」，
而不只是「哪组数字最高」。贝叶斯优化给的是后者。

## 三种策略

    grid      网格：笛卡尔积，适合 2–3 个参数、每个 2–3 档
    random    随机：空间大时用，固定采样数
    ablation  贪心消融：从默认出发，一次只动一个参数，留下有改善的

ablation 最省评估次数，也最容易解释结果 —— **推荐从它开始**。

## 用法

    python3 -m heavy.search.grid --strategy ablation --dry
    python3 -m heavy.search.grid --strategy grid --param ANCHOR_MIN_LINES=20,40,60

## 判据不是「通过率最高」

高到 100% 就没法区分（D16 的教训）。所以报告里同时给**区分度**：
如果所有配置的通过率一样，这组参数没被验证到，不能发布。
"""
from __future__ import annotations

import itertools
import json
import pathlib
import random
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent.parent
if not (ROOT / "pap").exists():
    ROOT = pathlib.Path("/root/workspace/agent-pap")
sys.path.insert(0, str(ROOT))

from heavy.contract import SPEC, validate, example   # noqa: E402
from heavy.eval import batch                          # noqa: E402


#: 降级契约（docs/TWO_LINES.md §11）。
LIGHT_FALLBACK = {
    "impl": "config/params.json",
    "semantics": "equivalent",
    "note": "手改 JSON 或直接用代码默认值。接口语义相同（都是「得到一组参数」），"
            "差别只在搜不到新组合 —— 但「用哪组参数」这件事本身不变。",
}

def grid_space(spec: dict[str, list]) -> list[dict]:
    """笛卡尔积。"""
    keys = list(spec)
    return [dict(zip(keys, combo)) for combo in itertools.product(*[spec[k] for k in keys])]


def random_space(spec: dict[str, list], n: int, seed: int = 0) -> list[dict]:
    """随机采样（可能重复，去重后返回）。"""
    rng = random.Random(seed)
    seen = set()
    out = []
    for _ in range(n):
        pick = {}
        for k, vals in spec.items():
            pick[k] = rng.choice(vals)
        key = tuple(sorted(pick.items()))
        if key in seen:
            continue
        seen.add(key)
        out.append(pick)
    return out


def apply_params(params: dict) -> None:
    """把一组参数写进临时 config 并让 Light 读到。

    用 `PAP_CONFIG` 环境变量 —— Light 的 `config.py` 会读它。
    这样不用改任何 Light 的代码，也不用写到项目根的 config/params.json。
    """
    import os
    from pap import config
    pf = ROOT / ".heavy_search_params.json"
    body = {"_meta": {"generated_by": "heavy/search/grid.py",
                      "generated_at": "search", "light_version": _light_version()}}
    body.update(params)
    pf.write_text(json.dumps(body, ensure_ascii=False, indent=1), encoding="utf-8")
    os.environ["PAP_CONFIG"] = str(pf)
    config.reload()


def _light_version() -> str:
    from pap import __version__
    return __version__


def cleanup_params() -> None:
    import os
    from pap import config
    os.environ.pop("PAP_CONFIG", None)
    (ROOT / ".heavy_search_params.json").unlink(missing_ok=True)
    config.reload()


def evaluate(params: dict, n: int, reps: int) -> dict:
    """跑一组参数，返回 {通过率, 轮次中位, token, 区分}。"""
    apply_params(params)
    cases = batch.load_cases(n)
    rows = []
    for c in cases:
        r = batch.run_one(c, "deepseek-flash", reps)
        rows.append(r)
    total = sum(r["reps"] for r in rows)
    ok = sum(r["pass"] for r in rows)
    return {
        "params": dict(params),
        "n": total,
        "pass": ok,
        "rate": ok / total if total else 0.0,
        "tokens": sum(r["tokens"] for r in rows),
    }


def ablation(default: dict, candidates: dict[str, list], n: int, reps: int) -> list[dict]:
    """贪心消融：一次只动一个参数，保留有改善的。

    为什么不是全网格：评估要调 API，全网格是 k^m 次增长。
    消融是 1 + m*(k-1) 次 —— 参数越多省得越多。
    **代价**：看不到参数间的交互。所以它是第一步，不是最后一步。
    """
    baseline = evaluate(default, n, reps)
    results = [dict(baseline, note="baseline")]
    best = dict(default)
    best_rate = baseline["rate"]
    for key, vals in candidates.items():
        for v in vals:
            if best.get(key) == v:
                continue
            trial = dict(best)
            trial[key] = v
            r = evaluate(trial, n, reps)
            r["note"] = f"{key}={v}"
            results.append(r)
            if r["rate"] > best_rate:
                best, best_rate = trial, r["rate"]
    return results


def report(results: list[dict]) -> str:
    if not results:
        return "没有结果"
    lines = [f"{'配置':<34}{'通过':<10}{'通过率':<10}token"]
    for r in results:
        cfg = r.get("note") or json.dumps(r["params"], ensure_ascii=False)[:30]
        lines.append(f"{cfg:<34}{r['pass']}/{r['n']:<7}{r['rate']:<10.0%}{r['tokens']}")
    rates = {round(r["rate"], 3) for r in results}
    lines.append("")
    if len(rates) == 1:
        lines.append("⚠ 所有配置通过率相同 —— 这组参数没被验证到，不能据此发布")
    else:
        best = max(results, key=lambda r: r["rate"])
        lines.append(f"最优：{best.get('note') or best['params']} "
                     f"（{best['rate']:.0%}，比基线 {results[0]['rate']:.0%}）")
    return "\n".join(lines)


def main() -> int:
    args = sys.argv[1:]
    if "--dry" in args:
        print("参数空间（来自 heavy.contract.SPEC）：")
        print(f"  {'参数':<22}{'范围':<18}建议档位")
        for k, s in SPEC.items():
            lo, hi, t = s["min"], s["max"], s["type"]
            if t is int:
                span = max(1, (hi - lo) // 3)
                sug = f"{lo}, {lo+span}, {lo+2*span}"
            else:
                sug = f"{lo}, {(lo+hi)/2:.2f}, {hi}"
            print(f"  {k:<22}[{lo}, {hi}]{'':<8}{sug}")
        print("\n示例 ablation 会用到的候选（3 档 × 每个参数）：")
        demo = {}
        for k, s in SPEC.items():
            lo, hi, t = s["min"], s["max"], s["type"]
            if t is int:
                span = max(1, (hi - lo) // 3)
                demo[k] = [lo, lo + span, lo + 2 * span]
            else:
                demo[k] = [round(lo, 2), round((lo + hi) / 2, 2), round(hi, 2)]
        print(json.dumps({k: v for k, v in list(demo.items())[:4]}, ensure_ascii=False, indent=1))
        print(f"\nablation 评估次数：1 + {len(demo)}×2 = {1 + len(demo)*2} 次（每次 n 条 × reps）")
        return 0

    strategy = "ablation"
    for i, a in enumerate(args):
        if a == "--strategy" and i + 1 < len(args):
            strategy = args[i + 1]
    n, reps = 3, 1
    for i, a in enumerate(args):
        if a == "--n" and i + 1 < len(args):
            n = int(args[i + 1])
        if a == "--reps" and i + 1 < len(args):
            reps = int(args[i + 1])

    from pap import config
    default = dict(config.load()[0])
    # 只用 SPEC 里、范围中间偏保守的档位
    candidates = {}
    for k, s in SPEC.items():
        lo, hi, t = s["min"], s["max"], s["type"]
        if t is int:
            span = max(1, (hi - lo) // 3)
            candidates[k] = [lo, lo + span, lo + 2 * span]
        else:
            candidates[k] = [round(lo, 2), round((lo + hi) / 2, 2), round(hi, 2)]

    print(f"策略 {strategy}，n={n} 条 × reps={reps}")
    try:
        if strategy == "ablation":
            results = ablation(default, candidates, n, reps)
        else:
            raise SystemExit(f"策略 {strategy} 尚未实现（先做 ablation）")
    finally:
        cleanup_params()

    print(report(results))
    out = ROOT / "experiments" / "out" / f"heavy_search_{strategy}.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(results, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"\n结果：{out}")

    # 只在有区分度时才建议发布
    rates = {round(r["rate"], 3) for r in results}
    if len(rates) > 1:
        best = max(results, key=lambda r: r["rate"])
        errs = validate(json.dumps({"_meta": {"generated_by": "heavy/search/grid.py",
                                              "generated_at": "2026-12-07",
                                              "light_version": _light_version()},
                                    **best["params"]}), light_version=_light_version())
        print(f"\n可发布的参数（校验{'通过' if not errs else '失败：' + str(errs)}）：")
        print(json.dumps(best["params"], ensure_ascii=False, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
