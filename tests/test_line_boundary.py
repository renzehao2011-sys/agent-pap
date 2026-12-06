"""两条线的边界测试（S1）。

守三条：

1. `pap/` 永远不 import `heavy/` —— 否则 Light 线用户被迫装 torch
2. `pap/` 里不出现重依赖 —— 同上，从另一面守
3. 没有 `config/params.json` 时默认值生效 —— 向后兼容的底线

这些断言的共同目的：**删掉整个 heavy/ 和 config/，Light 线照常工作**。
"""
from __future__ import annotations

import json
import pathlib
import re
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from pap import config  # noqa: E402

PAP = ROOT / "pap"
HEAVY_DEPS = ("import torch", "import transformers", "import optuna",
              "import triton", "import vllm", "from torch", "from transformers")


# 必须匹配**行首的 import 语句**，不能裸字符串搜。
# 第一版就是裸搜，"不许 import heavy" 这句 docstring 把测试自己判红了。
_IMPORT_HEAVY = re.compile(r"^\s*(?:from\s+heavy(?:\.[\w.]+)?\s+import|import\s+heavy\b)", re.M)


def test_light_never_imports_heavy():
    """pap/ 下任何模块都不许 import heavy.*"""
    bad = []
    for f in sorted(PAP.glob("*.py")):
        src = f.read_text(encoding="utf-8")
        for m in _IMPORT_HEAVY.finditer(src):
            bad.append(f"{f.name}: {m.group(0).strip()}")
    assert not bad, "Light 线不能依赖 Heavy 线：\n" + "\n".join(bad)


def test_heavy_deps_not_in_pap():
    """重依赖只许出现在 heavy/requirements.txt"""
    bad = []
    pat = re.compile(r"^\s*(?:import|from)\s+(torch|transformers|optuna|triton|vllm)\b", re.M)
    for f in sorted(PAP.glob("*.py")):
        src = f.read_text(encoding="utf-8")
        for m in pat.finditer(src):
            bad.append(f"{f.name}: {m.group(0).strip()}")
    assert not bad, "Light 线不许引入重依赖：\n" + "\n".join(bad)


def test_no_config_means_default(tmp_path):
    """没有配置文件时返回空覆盖，不告警、不报错。"""
    vals, notes = config.load(tmp_path / "不存在.json")
    assert vals == {}
    assert notes == []


def test_unknown_key_warns_not_silent(tmp_path):
    """拼错的键名要告警 —— 静默失效是本项目的经典错误形状（ERR-023）。"""
    p = tmp_path / "params.json"
    p.write_text(json.dumps({"ANCHOR_MIN_LINES": 48, "MAX_DETAIL_BYTE": 1}), encoding="utf-8")
    vals, notes = config.load(p)
    assert vals == {"ANCHOR_MIN_LINES": 48}
    assert any("MAX_DETAIL_BYTE" in n for n in notes), "未知键必须出现在告警里"


def test_meta_keys_skipped(tmp_path):
    """_meta 不该被当成参数；但缺 light_version 时要告警。"""
    from pap import __version__
    p = tmp_path / "params.json"
    p.write_text(json.dumps({"_meta": {"generated_by": "x", "light_version": __version__},
                             "BIG_FILE_LINES": 200}), encoding="utf-8")
    vals, notes = config.load(p)
    assert vals == {"BIG_FILE_LINES": 200}
    assert not notes, f"版本匹配时不该告警，实际：{notes}"


def test_meta_without_version_warns(tmp_path):
    """_meta 缺 light_version 必须告警 —— 否则「参数为什么不如预期」查不出来。"""
    p = tmp_path / "params.json"
    p.write_text(json.dumps({"_meta": {"generated_by": "x"}, "BIG_FILE_LINES": 200}),
                 encoding="utf-8")
    vals, notes = config.load(p)
    assert vals == {"BIG_FILE_LINES": 200}
    assert any("light_version" in n for n in notes), f"必须告警，实际：{notes}"


def test_meta_version_mismatch_warns(tmp_path):
    """版本不匹配要告警，但仍然加载（用户可能就想试）。"""
    p = tmp_path / "params.json"
    p.write_text(json.dumps({"_meta": {"light_version": "0.1.0"}, "BIG_FILE_LINES": 200}),
                 encoding="utf-8")
    vals, notes = config.load(p)
    assert vals == {"BIG_FILE_LINES": 200}, "不匹配也要加载，只是告警"
    assert any("0.1.0" in n for n in notes)


def test_broken_config_falls_back(tmp_path):
    """文件损坏要回退默认值并告警，不能抛异常让项目起不来。"""
    p = tmp_path / "params.json"
    p.write_text("{ 这不是 json", encoding="utf-8")
    vals, notes = config.load(p)
    assert vals == {}
    assert notes, "损坏的配置必须告警"


def test_every_config_key_is_known():
    """config/README.md 举的例子必须都在 OVERRIDABLE 里，防止文档与代码脱节。"""
    for k in ("ANCHOR_MIN_LINES", "MAX_DETAIL_BYTES", "step_run_budget"):
        assert k in config.OVERRIDABLE, f"{k} 不在 OVERRIDABLE，文档举例会静默失效"
