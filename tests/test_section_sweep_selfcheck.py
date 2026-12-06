"""ERR-018 反向验证：section_sweep 的自检必须能红。"""
import importlib.util
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))


def _mod():
    spec = importlib.util.spec_from_file_location(
        "section_sweep", ROOT / "experiments" / "section_sweep.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def test_selfcheck_passes_on_clean_config():
    assert _mod().selfcheck() == 0


def test_selfcheck_fails_when_a_subset_is_not_shorter():
    """塞一个和 full 一样的组进去 → 必须报错。

    这是 ERR-018 的核心：减法组的字节必须真的更少，
    否则「逐段切除」的读数全错（当年把 total-discount 写成 total+discount）。
    """
    m = _mod()
    m.CONFIGS = m.CONFIGS + [("fake_add", "假组", {})]
    assert m.selfcheck() == 1


def test_selfcheck_fails_when_ladder_not_monotonic(monkeypatch):
    """控制律阶梯不单调也必须红。"""
    m = _mod()
    orig = m.law_ladder
    def fake_ladder():
        rows = orig()
        # 把第 2 行改成比第 1 行还长
        rows[1] = dict(rows[1], bytes=rows[0]["bytes"] + 100)
        return rows
    m.law_ladder = fake_ladder
    assert m.selfcheck() == 1
