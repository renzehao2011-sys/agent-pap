"""Heavy 契约与 Light 参数表必须一致。

为什么：Heavy 产出参数，Light 读取。两侧零耦合，唯一接口是文件。
格式漂移后两边都不知道 —— 这是静默失效。

`heavy/contract.SPEC`（Heavy 侧的规范）与 `pap/config.OVERRIDABLE`
（Light 侧能识别的键）必须**键集合完全相同**：多一个少一个都会导致
「发布了但 Light 不认」或「Light 支持但 Heavy 不产出」。
"""
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from heavy import contract      # noqa: E402
from pap import config, __version__  # noqa: E402


def test_spec_keys_match_overridable():
    assert set(contract.SPEC) == set(config.OVERRIDABLE), (
        f"仅 Heavy 有：{set(contract.SPEC) - set(config.OVERRIDABLE)}；"
        f"仅 Light 有：{set(config.OVERRIDABLE) - set(contract.SPEC)}")


def test_example_passes_own_validation():
    errs = contract.validate(contract.example(__version__), light_version=__version__)
    assert errs == []


def test_version_mismatch_rejected():
    """参数是为某个 Light 版本搜的，版本不同必须报错。"""
    errs = contract.validate(contract.example("1.5.0"), light_version="1.6.0")
    assert any("1.5.0" in e and "1.6.0" in e for e in errs)


def test_unknown_key_rejected():
    import json
    body = json.loads(contract.example(__version__))
    body["NOT_A_PARAM"] = 1
    errs = contract.validate(json.dumps(body))
    assert any("未知参数" in e for e in errs)


def test_out_of_range_rejected():
    import json
    body = json.loads(contract.example(__version__))
    body["ANCHOR_MIN_LINES"] = 99999
    errs = contract.validate(json.dumps(body))
    assert any("超出范围" in e for e in errs)


def test_wrong_type_rejected():
    import json
    body = json.loads(contract.example(__version__))
    body["ANCHOR_MIN_LINES"] = "四十"
    errs = contract.validate(json.dumps(body))
    assert any("类型" in e for e in errs)


def test_bool_not_accepted_as_int():
    """True 是 int 的子类，必须显式排除 —— 否则 ANCHOR_MIN_LINES=true 会被放过。"""
    import json
    body = json.loads(contract.example(__version__))
    body["ANCHOR_MIN_LINES"] = True
    errs = contract.validate(json.dumps(body))
    assert any("类型" in e for e in errs)


def test_missing_meta_rejected():
    import json
    errs = contract.validate(json.dumps({"BIG_FILE_LINES": 150}))
    assert any("_meta" in e for e in errs)


def test_partial_override_allowed():
    """只覆盖部分参数是合法的（其余用默认值）。"""
    import json
    body = {"_meta": {"generated_by": "x", "generated_at": "y",
                      "light_version": __version__},
            "BIG_FILE_LINES": 200}
    assert contract.validate(json.dumps(body), light_version=__version__) == []
