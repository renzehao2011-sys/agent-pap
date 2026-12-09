"""S3 实验日志：字段完整、可解析、三件事分得清。

核心反向验证：`seed=None`（没设种子）和 `seed=0`（设了种子 0）
**必须能被区分**。分不清就是 ERR-023 的形状 —— 字段有值，但值是编的。
"""
import pathlib
import sys
import tempfile

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from tools import exp_log


def _tmp() -> pathlib.Path:
    return pathlib.Path(tempfile.mkdtemp()) / "log.tsv"


def test_record_writes_all_fields():
    log = _tmp()
    row = exp_log.record("light", "L2", {"a": 1}, 42, {"pass": 1}, "t", log=log)
    assert set(row) == set(exp_log.FIELDS)
    assert row["seed"] == "42"
    assert row["profile"] == "light"


def test_seed_none_differs_from_zero():
    """核心：没设种子 ≠ 种子 0。"""
    log = _tmp()
    a = exp_log.record("light", "L2", {}, None, {"x": 1}, log=log)
    b = exp_log.record("light", "L2", {}, 0, {"x": 1}, log=log)
    assert a["seed"] == "none"
    assert b["seed"] == "0"
    assert a["seed"] != b["seed"]
    assert "未设定种子" in a["note"]
    assert "未设定种子" not in b["note"]


def test_commit_is_real_or_unknown():
    c = exp_log._commit()
    assert c == "unknown" or (len(c) >= 7 and all(ch in "0123456789abcdef" for ch in c))


def test_eval_version_stable():
    """同样的金标集 → 同样的 eval_version。"""
    assert exp_log.eval_version() == exp_log.eval_version()
    assert len(exp_log.eval_version()) == 8


def test_tab_and_newline_sanitized():
    """tsv 里不能有 tab 和换行，否则整行错位。"""
    log = _tmp()
    row = exp_log.record("light", "L2", {"k": "a\tb\nc"}, 1, {"m": 1}, log=log)
    assert "\t" not in row["param_json"]
    assert "\n" not in row["param_json"]
    # 写出去之后仍能被正确解析
    assert len(exp_log.read(log)) == 1


def test_read_roundtrip():
    log = _tmp()
    exp_log.record("light", "L1", {"x": 2}, 7, {"pass": 3}, "n1", log=log)
    exp_log.record("heavy", "L3", {}, None, {"pass": 0}, "n2", log=log)
    rows = exp_log.read(log)
    assert len(rows) == 2
    assert rows[1]["profile"] == "heavy"
    assert rows[1]["seed"] == "none"


def test_read_rejects_bad_header():
    log = _tmp()
    log.write_text("a\tb\tc\n1\t2\t3\n", encoding="utf-8")
    try:
        exp_log.read(log)
    except ValueError as exc:
        assert "表头" in str(exc)
    else:
        raise AssertionError("表头不对必须报错，不能静默返回空")


def test_read_rejects_ragged_row():
    log = _tmp()
    exp_log.record("light", "L2", {}, 1, {}, log=log)
    # 手动加一行列数不对的
    with log.open("a", encoding="utf-8") as f:
        f.write("x\ty\n")
    try:
        exp_log.read(log)
    except ValueError as exc:
        assert "列" in str(exc)
    else:
        raise AssertionError("列数不对必须报错")


def test_invalid_profile_rejected():
    for bad in ("LIGHT", "", "other"):
        try:
            exp_log.record(bad, "L2", {}, 1, {}, log=_tmp())
        except ValueError:
            pass
        else:
            raise AssertionError(f"{bad!r} 应当被拒绝")


def test_empty_metric_is_noted():
    """metric 为空要留下说明 —— 空指标等于没量出东西。"""
    row = exp_log.record("light", "L2", {}, 1, {}, log=_tmp())
    assert "metric 为空" in row["note"]


# ── ERR-011：脚本变了，旧结果要能自动失效 ──

def test_script_hash_for_real_script(tmp_path, monkeypatch):
    """从真实脚本文件能算出 hash，不是 unknown。"""
    f = tmp_path / "exp.py"
    f.write_text("print(1)\n", encoding="utf-8")
    monkeypatch.setattr(sys, "argv", [str(f)])
    h = exp_log.script_hash()
    assert h != "unknown" and len(h) == 12


def test_script_hash_changes_with_content(tmp_path, monkeypatch):
    """这是 ERR-011 的核心：脚本改了，hash 必须变 —— 旧结果才能失效。"""
    f = tmp_path / "exp.py"
    f.write_text("print(1)\n", encoding="utf-8")
    monkeypatch.setattr(sys, "argv", [str(f)])
    a = exp_log.script_hash()
    f.write_text("print(2)\n", encoding="utf-8")
    b = exp_log.script_hash()
    assert a != b


def test_script_hash_unknown_when_no_script(monkeypatch):
    """REPL / -c / -m 时取不到脚本，返回 unknown 而不是编一个。"""
    monkeypatch.setattr(sys, "argv", ["-c"])
    assert exp_log.script_hash() == "unknown"


def test_old_log_without_script_hash_still_reads():
    """加列不能把历史日志作废 —— 那等于反着犯 ERR-011。"""
    import json
    log = _tmp()
    # 手写一个 9 列旧表头
    old_fields = exp_log.FIELDS[:-1]
    log.write_text(
        "\t".join(old_fields) + "\n" +
        "\t".join(["2026-12-01T00:00:00", "abc1234", "light", "L2", "{}",
                   "deadbeef", "42", json.dumps({"pass": 1}), "旧记录"]) + "\n",
        encoding="utf-8")
    rows = exp_log.read(log)
    assert len(rows) == 1
    assert rows[0]["script_hash"] == ""      # 旧行没有这列，读成空串
    assert rows[0]["note"] == "旧记录"
