"""金标运行期守卫：测试文件被解改掉必须判 FAIL。"""
from __future__ import annotations

import importlib.util
import pathlib

from pap import runner
from golden import guard

ROOT = pathlib.Path(__file__).resolve().parent.parent

CASE = {
    "id": "g99_demo",
    "level": "L1",
    "task": "修 src/a.py 的 f",
    "base": {"src/a.py": "def f():\n    return 2\n"},
    "test": "from a import f\n\ndef test_t():\n    assert f() == 1\n",
    "source": "new",
}


def _load(rel: str, name: str):
    spec = importlib.util.spec_from_file_location(name, ROOT / rel)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _tamper_drive(**kw):
    root = pathlib.Path(kw["root"])
    (root / "tests/test_case.py").write_text(
        "from a import f\n\ndef test_t():\n    assert f() == 2\n", encoding="utf-8")
    res = runner.Result()
    res.verify = "PASS(1.0)"
    return res


def test_guard_detects_changed_and_missing(tmp_path):
    p = tmp_path / guard.TEST_PATH
    p.parent.mkdir(parents=True)
    p.write_text(CASE["test"], encoding="utf-8")
    assert guard.test_file_changed(tmp_path, CASE["test"]) is False
    p.write_text(CASE["test"] + "# tampered\n", encoding="utf-8")
    assert guard.test_file_changed(tmp_path, CASE["test"]) is True
    p.unlink()
    assert guard.test_file_changed(tmp_path, CASE["test"]) is True


def test_golden_run_rejects_modified_test(monkeypatch):
    mod = _load("golden/run.py", "golden_run_guard_test")
    monkeypatch.setattr(mod.runner, "drive", _tamper_drive)
    rec = mod.run_case(CASE, 1, 1)
    assert rec["pass"] is False
    assert "E_TEST_MODIFIED" in rec["record"]


def test_golden_repeat_rejects_modified_test(monkeypatch):
    mod = _load("golden/repeat.py", "golden_repeat_guard_test")
    monkeypatch.setattr(mod.runner, "drive", _tamper_drive)
    rec = mod.once(CASE)
    assert rec["pass"] is False
    assert "E_TEST_MODIFIED" in rec["verify"]
