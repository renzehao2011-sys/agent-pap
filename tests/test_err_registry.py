"""错误注册表自身必须可信。

三条判据：
1. 表里写的**文件**必须存在
2. 表里写的**测试函数**必须真的在那个文件里
3. 每条登记的错误至少有一个测试守着

第 2 条是关键：只查文件存在是不够的 —— 测试改名了，表还指着旧名字，
等于「登记了但没人守」，比不登记更糟（因为看起来有人在守）。
"""
import ast
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from tests import err_registry as R  # noqa: E402


def test_registry_not_empty():
    assert R.ERR_TO_TESTS, "注册表不能是空的"


def test_every_entry_has_tests():
    bad = [e for e, i in R.ERR_TO_TESTS.items() if not i.get("tests")]
    assert not bad, f"这些错误没有登记任何测试：{bad}"


def test_every_file_exists():
    bad = []
    for err, info in R.ERR_TO_TESTS.items():
        for t in info["tests"]:
            f = t.split("::")[0]
            if not (ROOT / f).is_file():
                bad.append(f"{err} → {f} 不存在")
    assert not bad, "\n".join(bad)


def test_every_test_function_exists():
    """只查文件存在不够 —— 测试改名后，表指向旧名字就变成「假装有人守」。"""
    bad = []
    for err, info in R.ERR_TO_TESTS.items():
        for t in info["tests"]:
            f, _, fn = t.partition("::")
            p = ROOT / f
            if not p.is_file():
                continue                      # 上面那条负责报
            tree = ast.parse(p.read_text(encoding="utf-8"))
            names = {n.name for n in tree.body
                     if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))}
            if fn not in names:
                bad.append(f"{err} → {t} 里的 {fn} 不存在（改名了？）")
    assert not bad, "\n".join(bad)


def test_no_duplicate_err_keys():
    """字典本身不会重复，但配置里手写两次会互相覆盖 —— 用文本检查兜一层。"""
    import re
    src = (ROOT / "tests" / "err_registry.py").read_text(encoding="utf-8")
    keys = re.findall(r'^\s{4}"(ERR-\d+)":', src, re.M)
    dup = {k for k in keys if keys.count(k) > 1}
    assert not dup, f"重复登记：{dup}"
