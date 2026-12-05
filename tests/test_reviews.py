"""T13 审查归档：只写不改判。

这组测试防三件事：

1. **截断**：`runs` 表那条 `v.line()[:200]` 实测只能装 199 字节，七项 checks 加一条 reason 就溢出。
   归档必须装得下全部结构。
2. **写读不分**：一旦归档被读回做判据，`audit` 的语义就变了。
   所以 `reviews.py` 不许导出读函数，也不许 import `reviews_query`。
3. **判定侧依赖归档**：`audit` / `pipeline` 不得读历史审查——那是 T14 的事，不是判定的事。
"""
from __future__ import annotations

import ast
import pathlib

import pytest

from pap import reviews
from pap import reviews_query as RQ
from pap.audit import Verdict

ROOT = pathlib.Path(__file__).resolve().parent.parent


def _verdict(**over) -> Verdict:
    checks = {
        "C1_goal_live": "PASS", "C2_evidence": "FAIL", "C3_no_stale": "PASS",
        "C4_unbacked_ttl": "PASS", "C5_single_next": "PASS", "C6_test_roi": "FAIL",
        "C7_cut_respected": "PASS",
    }
    checks.update(over)
    return Verdict(checks=checks, score=0.71, action="NARROW",
                   reasons=["ttl 过期:c_001,c_002"])


def test_archive_writes_file_and_index(tmp_path):
    rid = reviews.archive(_verdict(), root=tmp_path)
    assert rid == "R001"
    assert (tmp_path / "reviews" / "R001.md").exists()
    assert (tmp_path / "reviews" / "INDEX.md").exists()


def test_all_seven_checks_survive(tmp_path):
    """核心价值：runs 表 200 字节装不下七项，归档必须装得下。"""
    rid = reviews.archive(_verdict(), root=tmp_path, progress_text="NOW: x",
                          diff_stat=" a.py | 2 +-", mandate={"intent": "mutate"})
    rec = RQ.load(rid, tmp_path)
    assert len(rec["checks"]) == 7
    assert rec["checks"]["C2_evidence"] == "FAIL"
    assert rec["checks"]["C1_goal_live"] == "PASS"


def test_line_is_actually_truncated_by_200():
    """守住前提：如果哪天 line() 变短了，这条测试会提醒「T13 的前提变了」。"""
    line = _verdict().line()
    assert len(line) >= 190, f"line() 现在 {len(line)} 字节，与 T13 立项测量（199）不符"


def test_ids_increment_and_never_reuse(tmp_path):
    a = reviews.archive(_verdict(), root=tmp_path)
    b = reviews.archive(_verdict(), root=tmp_path)
    assert (a, b) == ("R001", "R002")
    (tmp_path / "reviews" / "R001.md").unlink()
    c = reviews.archive(_verdict(), root=tmp_path)      # 删了也不复用 001
    assert c == "R003"


def test_index_rebuild_is_idempotent(tmp_path):
    for _ in range(3):
        reviews.archive(_verdict(), root=tmp_path)
    first = (tmp_path / "reviews" / "INDEX.md").read_text()
    reviews._rebuild_index(tmp_path)
    assert (tmp_path / "reviews" / "INDEX.md").read_text() == first


def test_read_side_returns_structure(tmp_path):
    reviews.archive(_verdict(), root=tmp_path, diff_stat=" a.py | 2 +-")
    idx = RQ.index(tmp_path)
    assert len(idx) == 1
    assert idx[0]["action"] == "NARROW"
    assert idx[0]["failed"] == "C2_evidence,C6_test_roi"
    assert RQ.failed_counts(tmp_path) == {"C2_evidence": 1, "C6_test_roi": 1}


def test_load_missing_raises(tmp_path):
    with pytest.raises(KeyError):
        RQ.load("R999", tmp_path)


# ── 只写不改判：结构守卫 ──────────────────────────────

def _imports_of(path: pathlib.Path) -> set[str]:
    tree = ast.parse(path.read_text(encoding="utf-8"))
    mods: set[str] = set()

    def _add(dotted: str) -> None:
        parts = dotted.split(".")
        if parts[0] == "pap" and len(parts) > 1:
            mods.add(parts[1])
        elif parts[0] != "pap":
            mods.add(parts[0])

    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for a in node.names:
                _add(a.name)
        elif isinstance(node, ast.ImportFrom) and node.module:
            _add(node.module)
            if node.module == "pap":
                for a in node.names:
                    mods.add(a.name)
    return mods


def test_reviews_does_not_import_query():
    """写侧不许认识读侧。认识就会出现「顺手读回来」的第一步。"""
    assert "reviews_query" not in _imports_of(ROOT / "pap" / "reviews.py")


def test_reviews_exports_no_read_function():
    """只写：模块里不许出现 load/index/since/failed_counts 这类读入口。"""
    tree = ast.parse((ROOT / "pap" / "reviews.py").read_text(encoding="utf-8"))
    funcs = {n.name for n in tree.body if isinstance(n, ast.FunctionDef)}
    banned = {"load", "index", "since", "failed_counts", "query", "read"}
    assert not (funcs & banned), f"reviews.py 出现了读函数：{funcs & banned}"


def test_judgment_side_does_not_read_reviews():
    """判定侧不许**读**历史审查——读回来做判据，归档就变成了判定输入。

    注意：**写**是允许的（而且要强制，见下一条）。
    第一版这里把 `reviews` 也禁了，结果 pipeline 无法接入归档，
    测试绿着但生产环境从不产出任何 review —— 又一次「绿着失效」。
    """
    for mod in ("audit", "pipeline", "runner", "step_run", "executor"):
        got = _imports_of(ROOT / "pap" / f"{mod}.py")
        assert "reviews_query" not in got, f"{mod}.py 读了 reviews_query —— 只记不改判被破坏"


def test_production_path_actually_archives():
    """机制存在 ≠ 机制被使用。

    这条断言生产路径**真的调用**了 `archive()`。
    没有它，T13 会停在「代码写了、测试过了、但没人写 reviews/」——
    和 v1.1 的 mutate_doc 一个形状（触发 0 次也算实现？）。
    """
    for mod in ("pipeline", "step_run"):
        src = (ROOT / "pap" / f"{mod}.py").read_text(encoding="utf-8")
        assert "rev.archive(" in src, f"{mod}.py 没有调用 reviews.archive()"
        assert "from pap import reviews as rev" in src, f"{mod}.py 没 import 写侧"
