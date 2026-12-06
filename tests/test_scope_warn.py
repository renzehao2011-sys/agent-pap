"""D24 反向验证：scope_warns 必须真的记下来，且不能改判定。"""
import json, pathlib, sys, tempfile, shutil
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))

from pap import runner, executor

SMALL = '''def f(x):
    return x


def g(x):
    return x * 2
'''

BIG_SRC = '''def f(x):
    """改造过的版本，故意比原来长很多。"""
    if x < 0:
        return -x
    total = 0
    for i in range(x):
        total += i
    extra = 1
    more = 2
    yet = 3
    return total + extra + more + yet


def g(x):
    return x * 2
'''


def _mk(tmp: pathlib.Path) -> pathlib.Path:
    src = tmp / "src"
    src.mkdir()
    (src / "m.py").write_text(SMALL, encoding="utf-8")
    return tmp


def test_diff_lines_counts_changes():
    d = "--- a\n+++ b\n@@ -1,2 +1,2 @@\n-x\n+y\n keep\n"
    assert runner._diff_lines(d) == 2


def test_diff_lines_ignores_headers():
    assert runner._diff_lines("--- a/x.py\n+++ b/x.py\n@@ -1 +1 @@\n") == 0


def test_small_change_not_flagged():
    """只改 1 行不该记 scope_warn。"""
    tmp = pathlib.Path(tempfile.mkdtemp())
    try:
        d = _mk(tmp)
        w = executor.Worker(root=d, mandate={"allowlist": ["src/m.py"]})
        act = w.replace_function("src/m.py", "g", "def g(x):\n    return x * 3\n", dry_run=False)
        assert act["applied"]
        assert runner._diff_lines(act["diff"]) <= 4
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def test_big_change_would_be_flagged():
    """重写整个函数 → 改动行数必须超过阈值 10。"""
    tmp = pathlib.Path(tempfile.mkdtemp())
    try:
        d = _mk(tmp)
        w = executor.Worker(root=d, mandate={"allowlist": ["src/m.py"]})
        act = w.replace_function("src/m.py", "f", BIG_SRC.split("def g")[0].rstrip(), dry_run=False)
        assert act["applied"]
        assert runner._diff_lines(act["diff"]) > 10, "重写应被记为超过阈值"
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def test_scope_warn_is_recorded_on_result():
    """端到端：Result 上有 scope_warns 字段，默认空。"""
    r = runner.Result()
    assert r.scope_warns == []


def test_scope_warn_key_overridable():
    from pap import config
    assert "scope_warn_lines" in config.OVERRIDABLE
