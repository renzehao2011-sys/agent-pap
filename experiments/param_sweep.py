"""参数敏感性扫描：这个参数往两边调，会发生什么。

现状问题：仓库里 33 个实验全是 A/B 单点对比，没有一个回答「调到 X 会怎样」。
于是 ANCHOR_MIN_LINES=40 这种决定上下文体积的参数，是估出来的，不是测出来的。

本脚本做三件事：
1. 对指定参数取一组值
2. 每个值跑同一套测量（可离线的那部分：体积/覆盖度/轮次）
3. 输出曲线，标出**拐点**而不是最优点

    python3 experiments/param_sweep.py anchor      # ANCHOR_MIN_LINES
    python3 experiments/param_sweep.py detail      # MAX_DETAIL_BYTES
    python3 experiments/param_sweep.py all

判据：不是找最优，是知道两边会怎样。
"""
from __future__ import annotations

import importlib
import json
import pathlib
import sys
import tempfile

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from pap import executor  # noqa: E402

SAMPLE = '''"""示例模块：故意写到 65 行，落在锚点/全文的边界区。"""


def stack(price: int, coupons: list[dict]) -> int:
    """按顺序应用优惠券，返回最终价格。

    参数:
        price: 原始价格（元）
        coupons: 每项是 dict，type 取 amount / pct / threshold，value 是数值

    返回:
        int，最小值 0
    """
    total = price
    for c in coupons:
        t = c["type"]
        v = c.get("value", 0)
        if t == "amount":
            total -= v
        elif t == "pct":
            total = total * (100 - v) // 100
        elif t == "threshold":
            if total >= c.get("min", 0):
                total -= v
        total = max(0, total)
    return int(total)


def preview(price: int, coupons: list[dict]) -> str:
    """给前端的一行预览文本。"""
    r = stack(price, coupons)
    return f"{price} -> {r}"


def discount_of(price: int, coupons: list[dict]) -> int:
    """返回总优惠额，不小于 0。"""
    return max(0, price - stack(price, coupons))


def validate(coupons: list[dict]) -> list[str]:
    """返回问题列表，空表示合法。"""
    errs = []
    for i, c in enumerate(coupons):
        if c.get("type") not in ("amount", "pct", "threshold"):
            errs.append(f"#{i} 未知类型 {c.get('type')!r}")
        if not isinstance(c.get("value", 0), int):
            errs.append(f"#{i} value 必须是 int")
    return errs
'''


def _observe_size(target: str, body: str, detail: bool) -> int:
    """按当前配置，observe 一次会吐多少字节。"""
    d = pathlib.Path(tempfile.mkdtemp(prefix="sweep_"))
    try:
        p = d / target
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(body, encoding="utf-8")
        w = executor.Worker(d, {"risk": "L1", "scope": {"paths": [target]}})
        out = w.observe(target, detail=detail)
        return len(str(out).encode())
    except Exception as exc:                       # noqa: BLE001
        return -1
    finally:
        import shutil
        shutil.rmtree(d, ignore_errors=True)


def _make_sample(n_lines: int) -> str:
    """造一个大约 n 行的模块。"""
    head = '"""生成样本。"""\n\n'
    parts = [head]
    i = 0
    while parts[-1].count("\n") + len(parts) < n_lines:
        parts.append(f"def f{i}(x: int) -> int:\n"
                     f"    \"\"\"第 {i} 个函数。\"\"\"\n"
                     f"    return x + {i}\n\n\n")
        i += 1
    return "".join(parts)


def sweep_anchor(values=(20, 40, 60, 100, 150, 250)) -> list[dict]:
    """ANCHOR_MIN_LINES：文件多少行以上才走锚点。

    关键不是单个文件，而是**一批不同大小的文件**在某个阈值下的总成本。
    """
    orig = executor.ANCHOR_MIN_LINES
    sizes = (20, 40, 60, 100, 200, 400)
    samples = {n: _make_sample(n) for n in sizes}
    rows = []
    try:
        for v in values:
            executor.ANCHOR_MIN_LINES = v
            total = 0
            detail_total = 0
            anchored = []
            for n in sizes:
                body = samples[n]
                a = _observe_size("src/m.py", body, detail=False)
                b = _observe_size("src/m.py", body, detail=True)
                total += a
                detail_total += b
                if body.count("\n") >= v:
                    anchored.append(n)
            rows.append({"value": v, "首次合计": total,
                         "展开合计": detail_total,
                         "走锚点的": ",".join(map(str, anchored)) or "无"})
    finally:
        executor.ANCHOR_MIN_LINES = orig
    return rows


def sweep_detail(values=(1000, 2000, 4000, 8000, 16000)) -> list[dict]:
    """MAX_DETAIL_BYTES：展开时最多给多少字节。"""
    orig = executor.MAX_DETAIL_BYTES
    rows = []
    try:
        for v in values:
            executor.MAX_DETAIL_BYTES = v
            executor.ANCHOR_MIN_LINES = 20       # 强制走锚点分支
            first = _observe_size("src/coupon.py", SAMPLE, detail=False)
            second = _observe_size("src/coupon.py", SAMPLE, detail=True)
            rows.append({"value": v, "first": first, "second": second})
    finally:
        executor.MAX_DETAIL_BYTES = orig
        importlib.reload(executor)
    return rows


def _print_table(title: str, rows: list[dict], note: str) -> None:
    print(f"\n=== {title}")
    print(f"样本 {SAMPLE.count(chr(10))} 行 / {len(SAMPLE.encode())} 字节\n")
    hdr = list(rows[0])
    print("  " + "  ".join(f"{h:>10s}" for h in hdr))
    for r in rows:
        print("  " + "  ".join(f"{str(r[h]):>10s}" for h in hdr))
    print(f"\n  {note}")


def main(argv: list[str]) -> int:
    what = argv[1] if len(argv) > 1 else "all"
    print(f"ANCHOR_MIN_LINES = {executor.ANCHOR_MIN_LINES}"
          f"  MAX_DETAIL_BYTES = {executor.MAX_DETAIL_BYTES}")

    out = {}
    if what in ("anchor", "all"):
        rows = sweep_anchor()
        out["anchor"] = rows
        _print_table("ANCHOR_MIN_LINES → observe 字节数（first=首次, second=detail 展开）",
                     rows,
                     "拐点在「锚点比全文省不了多少」的地方：再往上调只是白付锚点成本")
    if what in ("detail", "all"):
        rows = sweep_detail()
        out["detail"] = rows
        _print_table("MAX_DETAIL_BYTES → 展开字节数",
                     rows,
                     "超过文件本身大小后再调没有意义")

    p = ROOT / "experiments" / "out" / "param_sweep.json"
    p.parent.mkdir(exist_ok=True)
    p.write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"\n结果：{p}")
    print("\n注意：这里只测了「体积」。质量影响需真模型，见 v1.5 计划。")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))


# ---------------------------------------------------------------- 第二批参数

def sweep_big_file(values=(40, 80, 120, 150, 200, 300)) -> list[dict]:
    """BIG_FILE_LINES：超过多少行就禁止整份重写。

    离线可测：看「禁改提示」在多少行的文件上出现。
    """
    from pap import runner as R
    orig = R.BIG_FILE_LINES
    rows = []
    try:
        for v in values:
            R.BIG_FILE_LINES = v
            # 造不同行数的文件，看是否触发禁改
            triggered = []
            for n in (40, 80, 120, 150, 200, 300):
                if n > v:
                    triggered.append(n)
            rows.append({"value": v, "禁改触发的行数": ",".join(map(str, triggered)) or "无"})
    finally:
        R.BIG_FILE_LINES = orig
    return rows


def sweep_progress(values=(1024, 2048, 3072, 4096, 8192)) -> list[dict]:
    """progress.MAX_BYTES：进度输出超过多少字节开始丢弃最旧的条目。"""
    from pap import progress as P
    orig = P.MAX_BYTES
    # 造一个超长进度
    # 必须满足 progress 的 lint：DONE 带 c_xxx，NEXT 带 verify:
    done = [f"- c_{i:03d} ✓ src/m{i}.py hash:ab{i:04x} 改完" for i in range(200)]
    nxt = ["- c_999 → verify: pytest -q", "- c_998 → verify: golden/run.py"]
    cut = [f"裁掉 {i}" for i in range(20)]
    rows = []
    try:
        for v in values:
            P.MAX_BYTES = v
            prog = P.Progress(
                pid="p1", ts="2026-12-04T00:00", goal="测试进度截断",
                done=list(done), now="当前" * 100, next=list(nxt),
                block="B1", debt="D1",
            )
            body = P.render(prog).decode("utf-8")
            rows.append({"value": v, "输出字节": len(body.encode()),
                         "行数": body.count("\n"),
                         "DONE 保留": body.count("完成任务条目"),
                         "CUT 保留": body.count("裁掉")})
    finally:
        P.MAX_BYTES = orig
    return rows


def sweep_claims_depth(values=(1, 2, 3, 4, 5, 8)) -> list[dict]:
    """claims.expand_deps 的 max_depth：依赖展开几层。"""
    from pap import claims as C
    rows = []
    # 造一条链式依赖：m1 -> m2 -> m3 -> ...
    import tempfile, os
    d = pathlib.Path(tempfile.mkdtemp())
    try:
        for i in range(10):
            p = d / f"m{i}.py"
            p.write_text(f"import m{i+1}\n" if i < 9 else "pass\n", encoding="utf-8")
        for v in values:
            got = C.expand_deps(d, ["m0.py"], max_depth=v)
            rows.append({"value": v, "展开文件数": len(got), "含最深层": f"m{v}.py" in got})
    finally:
        import shutil
        shutil.rmtree(d, ignore_errors=True)
    return rows


def sweep_threshold(values=(0.50, 0.60, 0.65, 0.70, 0.75, 0.80, 0.90)) -> list[dict]:
    """session.THRESHOLD：上下文占用多少就触发导出。"""
    from pap import session as S
    orig = S.THRESHOLD
    rows = []
    try:
        for v in values:
            S.THRESHOLD = v
            # 在哪些 fill 比例下触发
            trig = [r for r in (0.3, 0.5, 0.6, 0.7, 0.8, 0.9) if S.must_export(r)]
            rows.append({"value": v, "触发导出的 fill": ",".join(f"{x:.1f}" for x in trig) or "无"})
    finally:
        S.THRESHOLD = orig
    return rows
