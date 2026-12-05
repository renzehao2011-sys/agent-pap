"""T13 审查归档：把一次 `audit.Verdict` 落成可读、可查的文件。

**只写不改判。** 本模块不导出任何读函数——读在 `reviews_query.py`。

为什么要拆两个模块：

现在 `audit` 只往 `runs` 表写 `v.line()[:200]`。实测七项 checks 全写出来是 199 字节，
再加一条 reason 就截断。下一轮想复用这次审查的结论，没有东西读得懂。

但「归档」一旦被读回做判据，就变成了新的判定输入，`audit` 的语义就变了。
所以物理上分开：写在这里，读在那里，`gen_deps` 断言 `audit`/`pipeline` 不得依赖读侧。

产物：
    reviews/R001.md   一次审查一个文件，前言机器可读
    reviews/INDEX.md  一行一条
"""
from __future__ import annotations

import pathlib
import re
import time

REVIEWS_DIR = "reviews"
_ID_RE = re.compile(r"^R(\d{3,})\.md$")


def _dir(root: pathlib.Path | str) -> pathlib.Path:
    d = pathlib.Path(root) / REVIEWS_DIR
    d.mkdir(parents=True, exist_ok=True)
    return d


def _next_id(root: pathlib.Path | str) -> str:
    """取现有最大编号 +1。编号只增不减，不复用已删的号。"""
    d = pathlib.Path(root) / REVIEWS_DIR
    nums = [0]
    if d.exists():
        for f in d.iterdir():
            m = _ID_RE.match(f.name)
            if m:
                nums.append(int(m.group(1)))
    return f"R{max(nums) + 1:03d}"


def archive(verdict, *, root: pathlib.Path | str = ".", progress_text: str = "",
            diff_stat: str = "", mandate: dict | None = None,
            note: str = "", ts: int | None = None) -> str:
    """把一次审查写成 `reviews/R###.md` 并更新 `INDEX.md`。返回编号。

    只写，不返回可判定的结构——返回值只是 id 字符串。
    想让后续轮次读到它，必须显式 `from pap import reviews_query`。
    """
    root = pathlib.Path(root)
    _dir(root)                       # 先建目录：_next_id 只读不建，首次归档会写失败
    rid = _next_id(root)
    ts = int(ts if ts is not None else time.time())
    _write_review(root, rid, verdict, ts, progress_text, diff_stat, mandate, note)
    _rebuild_index(root)
    return rid


def _write_review(root: pathlib.Path, rid: str, v, ts: int, progress_text: str,
                  diff_stat: str, mandate: dict | None, note: str) -> None:
    date = time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(ts))
    lines = [
        "---",
        f"id: {rid}",
        f"ts: {ts}",
        f"time: {date}",
        f"action: {v.action}",
        f"score: {v.score:.2f}",
        f"checks_total: {len(v.checks)}",
        f"failed: {','.join(k for k, x in v.checks.items() if x not in ('PASS', 'OK'))}",
        "---",
        "",
        f"# {rid} · {v.action} · score {v.score:.2f}",
        "",
        f"{date}",
        "",
        "## 七问",
        "",
        "| 检查 | 结果 |",
        "|---|---|",
    ]
    # 七项全写。这里不截断——200 字节那个限制是 runs 表的，不是归档的。
    for k, x in v.checks.items():
        mark = "✓" if x in ("PASS", "OK") else "✗"
        lines.append(f"| {k} | {mark} {x} |")

    if v.reasons:
        lines += ["", "## reasons", ""]
        lines += [f"- {r}" for r in v.reasons]

    if mandate:
        lines += ["", "## mandate", ""]
        lines += [f"- `{k}`: {mandate[k]}" for k in sorted(mandate)]

    if diff_stat.strip():
        lines += ["", "## diff --stat", "", "```", diff_stat.strip(), "```"]

    if note.strip():
        lines += ["", "## note", "", note.strip()]

    if progress_text.strip():
        lines += ["", "## progress 原文", "", "```", progress_text.strip(), "```"]

    path = root / REVIEWS_DIR / f"{rid}.md"
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def _rebuild_index(root: pathlib.Path) -> None:
    """从文件重建索引。不维护增量状态——索引坏了重跑一次就对。"""
    d = _dir(root)
    rows = []
    for f in sorted(d.iterdir(), key=lambda p: p.name):
        m = _ID_RE.match(f.name)
        if not m:
            continue
        head = {}
        for ln in f.read_text(encoding="utf-8").splitlines()[1:20]:
            if ln.strip() == "---":
                break
            if ": " in ln:
                k, _, val = ln.partition(": ")
                head[k.strip()] = val.strip()
        rows.append((m.group(1), head))

    out = [
        "# 审查索引",
        "",
        "由 `pap/reviews.py` 自动生成，别手改。重建：删掉本文件后跑任意一次 `archive()`。",
        "",
        f"共 {len(rows)} 条。",
        "",
        "| 编号 | 时间 | 动作 | score | 挂了哪几项 |",
        "|---|---|---|---|---|",
    ]
    for num, h in rows:
        out.append(
            f"| [{num}](./{num}.md) | {h.get('time', '')} | {h.get('action', '')} "
            f"| {h.get('score', '')} | {h.get('failed', '') or '—'} |"
        )
    (d / "INDEX.md").write_text("\n".join(out) + "\n", encoding="utf-8")
