"""T13 读侧：查 `reviews/` 里的历史审查。

**和 `reviews.py` 物理分开，是为了让「只记不改判」在依赖图上可验证。**

`gen_deps` 有一条断言：`audit` / `pipeline` 不得依赖本模块。
一旦有人顺手把归档读回做判据，「归档」就变成了判定输入，`audit` 的语义就悄悄变了。

谁可以读：`T14 审查触发`（抽检权重）、报告脚本、人。
谁不许读：`audit`、`pipeline`、`runner`——任何参与判定的位置。
"""
from __future__ import annotations

import pathlib
import re

REVIEWS_DIR = "reviews"
_ID_RE = re.compile(r"^R(\d{3,})\.md$")


def _root(root: pathlib.Path | str = ".") -> pathlib.Path:
    return pathlib.Path(root)


def index(root: pathlib.Path | str = ".") -> list[dict]:
    """所有审查的元信息，按编号升序。不读正文。"""
    d = _root(root) / REVIEWS_DIR
    if not d.exists():
        return []
    rows = []
    for f in sorted(d.iterdir(), key=lambda p: p.name):
        m = _ID_RE.match(f.name)
        if not m:
            continue
        rows.append(_head(f))
    return rows


def load(rid: str, root: pathlib.Path | str = ".") -> dict:
    """读一条完整记录：元信息 + 七问表 + 各段正文。"""
    f = _root(root) / REVIEWS_DIR / f"{rid}.md"
    if not f.exists():
        raise KeyError(f"没有这条审查：{rid}")
    text = f.read_text(encoding="utf-8")
    rec = _parse(text)
    rec["id"] = rid
    return rec


def since(ts: int, root: pathlib.Path | str = ".") -> list[dict]:
    """取某一时刻之后的审查（含）。T14 标定抽检比例时用。"""
    return [r for r in index(root) if int(r.get("ts", 0)) >= int(ts)]


def failed_counts(root: pathlib.Path | str = ".") -> dict[str, int]:
    """每一项检查挂过几次。用来看「哪一问最常拦人」。"""
    out: dict[str, int] = {}
    for r in index(root):
        failed = (r.get("failed") or "").strip()
        if not failed or failed == "—":
            continue
        for k in failed.split(","):
            k = k.strip()
            if k:
                out[k] = out.get(k, 0) + 1
    return dict(sorted(out.items(), key=lambda kv: -kv[1]))


def _head(f: pathlib.Path) -> dict:
    """只读 front-matter，不为索引读全文。"""
    head: dict = {}
    with f.open(encoding="utf-8") as fh:
        first = fh.readline().strip()
        if first != "---":
            return head
        for ln in fh:
            if ln.strip() == "---":
                break
            if ": " in ln:
                k, _, v = ln.partition(": ")
                head[k.strip()] = v.strip()
    return head


def _parse(text: str) -> dict:
    """拆成 front-matter / 七问表 / 段落正文。"""
    lines = text.splitlines()
    if not lines or lines[0].strip() != "---":
        return {"raw": text}
    end = next((i for i, ln in enumerate(lines[1:], 1) if ln.strip() == "---"), None)
    if end is None:
        return {"raw": text}

    head: dict = {}
    for ln in lines[1:end]:
        if ": " in ln:
            k, _, v = ln.partition(": ")
            head[k.strip()] = v.strip()

    checks: dict[str, str] = {}
    sections: dict[str, str] = {}
    cur = None
    buf: list[str] = []
    body = lines[end + 1:]
    in_table = False
    for ln in body:
        if ln.startswith("## "):
            if cur:
                sections[cur] = "\n".join(buf).strip()
            cur, buf, in_table = ln[3:].strip(), [], False
            continue
        if cur == "七问":
            if ln.startswith("|---") or ln.startswith("| 检查"):
                in_table = True
                continue
            if in_table and ln.startswith("|"):
                parts = [p.strip() for p in ln.strip("|").split("|")]
                if len(parts) >= 2:
                    checks[parts[0]] = parts[1].lstrip("✓✗ ").strip()
                continue
        buf.append(ln)
    if cur:
        sections[cur] = "\n".join(buf).strip()

    head["checks"] = checks
    head["sections"] = sections
    return head
