"""check_exp_log 的反向验证：坏日志必须红。"""
import pathlib
import sys
import tempfile

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from tools import check_exp_log, exp_log


def _write(rows: list[list[str]]) -> pathlib.Path:
    p = pathlib.Path(tempfile.mkdtemp()) / "log.tsv"
    lines = ["\t".join(exp_log.FIELDS)]
    lines += ["\t".join(r) for r in rows]
    p.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return p


def _row(commit="abc1234", seed="42", eval_v="deadbeef", ts="2026-12-09T00:00:00",
         script_h="abc123def456"):
    return [ts, commit, "light", "L2", "{}", eval_v, seed, '{"pass":1}', "n", script_h]


def test_missing_log_passes():
    """还没跑过实验不算错。"""
    assert check_exp_log.check(pathlib.Path("/tmp/nope-xyz.tsv")) == []


def test_healthy_log_passes():
    assert check_exp_log.check(_write([_row(), _row(seed="none")])) == []


def test_empty_commit_fails():
    bad = check_exp_log.check(_write([_row(commit="")]))
    assert any("commit 为空" in b for b in bad)


def test_empty_seed_fails():
    """seed 不能空 —— 没设种子要写 none，不能留白。"""
    bad = check_exp_log.check(_write([_row(seed="")]))
    assert any("seed 为空" in b for b in bad)


def test_bad_seed_fails():
    bad = check_exp_log.check(_write([_row(seed="abc")]))
    assert any("既不是数字也不是 none" in b for b in bad)


def test_seed_zero_is_valid():
    """seed=0 是合法值，不能因为像假值就判错。"""
    assert check_exp_log.check(_write([_row(seed="0")])) == []


def test_majority_unknown_commit_fails():
    rows = [_row(commit="unknown") for _ in range(3)] + [_row()]
    bad = check_exp_log.check(_write(rows))
    assert any("commit=unknown" in b for b in bad)


def test_half_unknown_is_tolerated():
    """正好一半 unknown 不报（阈值是「超过一半」）。"""
    rows = [_row(commit="unknown"), _row(commit="unknown"),
            _row(), _row()]
    assert check_exp_log.check(_write(rows)) == []


def test_bad_header_fails():
    p = pathlib.Path(tempfile.mkdtemp()) / "log.tsv"
    p.write_text("a\tb\n1\t2\n", encoding="utf-8")
    bad = check_exp_log.check(p)
    assert any("格式坏了" in b for b in bad)


def test_empty_seed_section_fails():
    p = pathlib.Path(tempfile.mkdtemp()) / "log.tsv"
    p.write_text("\t".join(exp_log.FIELDS) + "\n", encoding="utf-8")
    bad = check_exp_log.check(p)
    assert any("没有数据行" in b for b in bad)


def test_wiring_passes_now():
    """当前 9 个写 out/ 的脚本都已接线。"""
    assert check_exp_log.check_wiring() == []


def test_wiring_detects_unwired_script(tmp_path, monkeypatch):
    """反向验证：造一个写 out/ 但没调 exp_log 的脚本，必须被抓到。"""
    fake_root = tmp_path / "root"
    (fake_root / "experiments").mkdir(parents=True)
    (fake_root / "experiments" / "bad_exp.py").write_text(
        'OUT = "x"\nOUT.write_text("x")\n', encoding="utf-8")
    monkeypatch.setattr(check_exp_log, "ROOT", fake_root)
    bad = check_exp_log.check_wiring()
    assert len(bad) == 1
    assert "bad_exp.py" in bad[0]


def test_wiring_ignores_scripts_without_out(tmp_path, monkeypatch):
    """不写 out/ 的脚本不用接线（比如纯计算脚本）。"""
    fake_root = tmp_path / "root"
    (fake_root / "experiments").mkdir(parents=True)
    (fake_root / "experiments" / "pure.py").write_text("print(1)\n", encoding="utf-8")
    monkeypatch.setattr(check_exp_log, "ROOT", fake_root)
    assert check_exp_log.check_wiring() == []


def test_unknown_script_hash_fails():
    """ERR-011：script_hash=unknown 说明取不到脚本，旧结果无法失效。"""
    bad = check_exp_log.check(_write([_row(script_h="unknown")]))
    assert any("script_hash=unknown" in b for b in bad)


def test_empty_script_hash_tolerated():
    """旧行没有这列（空串）不该报 —— 只有「新行明确 unknown」才是问题。"""
    assert check_exp_log.check(_write([_row(script_h="")])) == []
