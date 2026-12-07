"""Heavy 包的可发布性：结构、元数据、边界。

## 本机能验证什么、不能验证什么

**能**：pyproject 语法、包列表与实际目录一致、版本与 Light 同步、
      核心依赖为空、每个子模块可 import。

**不能**：真正构建 wheel —— 本机没有 setuptools（离线环境装不上）。
      这一条写在这里不是免责，是提醒：在能联网的机器上跑一次
      `pip install ./heavy` 才算真验过。
"""
import pathlib
import sys
import tomllib

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

HEAVY = ROOT / "heavy"


def _pyproject() -> dict:
    return tomllib.loads((HEAVY / "pyproject.toml").read_text(encoding="utf-8"))


def test_pyproject_parses():
    d = _pyproject()
    assert d["project"]["name"] == "pap-heavy"
    assert d["build-system"]["build-backend"] == "setuptools.build_meta"


def test_version_matches_light():
    """Heavy 的版本必须跟 Light 同步 —— 参数是为某个 Light 版本搜的。"""
    from pap import __version__
    assert _pyproject()["project"]["version"] == __version__


def test_core_dependencies_empty():
    """核心依赖必须为空：装 Heavy 不该拖进 torch 之类。"""
    assert _pyproject()["project"]["dependencies"] == []


def test_declared_packages_exist():
    """pyproject 声明的每个包都必须是真实目录，且有 __init__.py。"""
    pkgs = _pyproject()["tool"]["setuptools"]["packages"]
    for p in pkgs:
        d = ROOT / p.replace(".", "/")
        assert d.is_dir(), f"{p} 声明了但目录不存在"
        assert (d / "__init__.py").exists(), f"{p} 缺 __init__.py"


def test_all_heavy_subpackages_declared():
    """磁盘上的每个子包也必须被声明 —— 否则装了之后 import 不到。"""
    pkgs = set(_pyproject()["tool"]["setuptools"]["packages"])
    on_disk = set()
    for d in HEAVY.rglob("__init__.py"):
        rel = d.parent.relative_to(ROOT)
        on_disk.add(".".join(rel.parts))
    assert on_disk <= pkgs, f"未声明：{on_disk - pkgs}"


def test_modules_importable():
    """三个可用模块必须能 import。"""
    import heavy.contract
    import heavy.eval.batch
    import heavy.search.grid
    import heavy.train
    assert heavy.contract.SPEC
    assert heavy.train.STATUS["implemented"] is False


def test_requirements_has_no_hard_dep():
    """requirements.txt 里不该有未注释的 torch（那是 extras）."""
    text = (HEAVY / "requirements.txt").read_text(encoding="utf-8")
    for line in text.splitlines():
        s = line.strip()
        if not s or s.startswith("#"):
            continue
        assert "torch" not in s and "transformers" not in s, \
            f"torch 类重依赖必须在 pyproject extras 里：{s}"


def test_license_present():
    assert (HEAVY / "LICENSE").exists()


def test_readme_present():
    assert (HEAVY / "README.md").exists()
