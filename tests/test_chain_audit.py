"""链路审计必须能抓到那三处真实缺陷的形状。

扫描器的价值在于「它抓得到」，所以要喂它真实的错误写法来验证。
"""
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent / "tools"))
import chain_audit as CA  # noqa: E402


def _scan(src: str) -> list[str]:
    """扫一段源码，返回命中的规则 id。"""
    p = pathlib.Path(__file__).parent / "_tmp_chain_probe.py"
    try:
        p.write_text(src, encoding="utf-8")
        return [h["rule"]["id"] for h in CA.scan(p)]
    finally:
        p.unlink(missing_ok=True)


def test_catches_list_dict_assigned_to_slot():
    """ERR-007 的形状：list(dict) 赋给下游槽位。"""
    hits = _scan('ctx_delta["delta"] = list(expand)\n')
    assert "CHAIN-KEYS" in hits


def test_allows_explicit_value_list():
    """正确写法不该被误报。"""
    hits = _scan('ctx_delta["delta"] = [expand[k] for k in expand]\n')
    assert "CHAIN-KEYS" not in hits


def test_allows_sorted():
    """sorted() 是排序，不是取值，不许报。"""
    hits = _scan('names = sorted(tools)\n')
    assert "CHAIN-KEYS" not in hits


def test_catches_enumerated_internal_key_filter():
    """ERR-008 的形状：逐个列举内部键来排除。"""
    hits = _scan('ctx = {k: v for k, v in obs.items() if k != "__same__"}\n')
    assert "CHAIN-INTERNAL" in hits


def test_allows_prefix_filter():
    hits = _scan('ctx = {k: v for k, v in obs.items() if not k.startswith("__")}\n')
    assert "CHAIN-INTERNAL" not in hits


def test_catches_bare_success_return():
    """ERR-009 的形状：成功返回不说明改了什么。"""
    hits = _scan('def f():\n    return {"applied": True, "diff": d}\n')
    assert "CHAIN-BOOL" in hits


def test_allows_actioned_return():
    hits = _scan('def f():\n    return {"applied": True, "action": "replaced", "diff": d}\n')
    assert "CHAIN-BOOL" not in hits


def test_catches_tautological_assert():
    """ERR-015 的形状：恒真断言。"""
    hits = _scan('assert obs.obs_rounds if False else True\n')
    assert "CHAIN-TAUTO" in hits
