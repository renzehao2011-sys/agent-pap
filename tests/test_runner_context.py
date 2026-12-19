"""T7 runner 接入：tag / summary / omitted / tag 展开 / retention pin。"""
from __future__ import annotations

import json
import pathlib

from pap import runner
from pap.context import ContextArchive, RetentionSignals, TIERS, estimate_tokens
from pap.pressure import PressurePolicy


IR = {"intent": "mutate", "scope": {"paths": ["src/a.py", "src/b.py"]},
      "mandate": {"id": "mnt_t", "intent": "mutate", "risk": "L1", "ttl": 900,
                  "scope": {"paths": ["src/a.py", "src/b.py"]}}}


def _ws(tmp_path: pathlib.Path) -> pathlib.Path:
    (tmp_path / "src").mkdir()
    (tmp_path / "src/a.py").write_text("def a():\n    return 'AAA'\n", encoding="utf-8")
    (tmp_path / "src/b.py").write_text("def b():\n    return 'BBB'\n", encoding="utf-8")
    (tmp_path / "tests").mkdir()
    (tmp_path / "tests/test_a.py").write_text("def test_t():\n    assert True\n",
                                              encoding="utf-8")
    return tmp_path


def _need(*targets: str) -> str:
    lines = ["=== META ===", "s: need", "conf: 0.5", "next: ME", "intent: mutate",
             "tokens_used: 1 / 400", "verify: NOT_RUN(0)", "artifacts: []",
             "=== DELTA ==="]
    lines += [f"- need: observe {t}" for t in targets]
    lines += ["=== NOTE ===", "看"]
    return "\n".join(lines)


def _search(query: str) -> str:
    return "\n".join([
        "=== META ===", "s: need", "conf: 0.5", "next: ME", "intent: mutate",
        "tokens_used: 1 / 400", "verify: NOT_RUN(0)", "artifacts: []",
        "=== DELTA ===", f"- need: search {query}", "=== NOTE ===", "搜",
    ])


def _line(user: str, key: str) -> str:
    return next(line for line in user.splitlines() if line.startswith(key + "="))


def _obs(user: str) -> dict:
    return json.loads(_line(user, "obs")[len("obs="):])


def test_obs_exposes_tag_and_l1_summary(tmp_path):
    root = _ws(tmp_path)
    seen: list[str] = []

    def call(_s, u, _m):
        seen.append(u)
        return {"text": _need("src/a.py")}

    runner.drive(root=root, task="看 src/a.py", ir=IR, mandate=IR["mandate"],
                 slot="v_lean", call=call, test_path="tests/test_a.py", max_turns=2)
    entry = _obs(seen[1])["src/a.py"]
    assert entry["tag"].startswith("§E") and entry["tag"].endswith("§")
    assert "函数" in entry["summary"]
    assert "def a" not in json.dumps(entry, ensure_ascii=False)


def test_same_sha_keeps_same_tag_and_summary(tmp_path):
    """文件没变时 tag/summary 必须同字节，前缀缓存才不会被自己打穿。"""
    root = _ws(tmp_path)
    seen: list[str] = []

    def call(_s, u, _m):
        seen.append(u)
        return {"text": _need("src/a.py")}

    runner.drive(root=root, task="看 src/a.py", ir=IR, mandate=IR["mandate"],
                 slot="v_lean", call=call, test_path="tests/test_a.py", max_turns=3)
    first = _obs(seen[1])["src/a.py"]
    second = _obs(seen[2])["src/a.py"]
    assert first == second


def test_budget_omits_then_tag_expands(tmp_path):
    root = _ws(tmp_path)
    seen: list[str] = []

    def call(_s, u, _m):
        seen.append(u)
        if len(seen) == 1:
            return {"text": _need("src/a.py", "src/b.py")}
        if len(seen) == 2:
            return {"text": _need(_obs(u)["src/a.py"]["tag"])}
        return {"text": _need("src/a.py")}

    runner.drive(root=root, task="看两个文件", ir=IR, mandate=IR["mandate"],
                 slot="v_lean", call=call, test_path="tests/test_a.py", max_turns=3,
                 context_budget=1, context_protected=0)
    omitted = _line(seen[1], "omitted")
    assert "§E1§" in omitted
    assert "def a" not in _line(seen[1], "delta")
    assert "def a" in _line(seen[2], "delta"), "显式 tag expand 必须绕过预算"


def test_retention_pin_keeps_older_entry(tmp_path):
    root = _ws(tmp_path)
    seen: list[str] = []

    def call(_s, u, _m):
        seen.append(u)
        return {"text": _need("src/a.py", "src/b.py")}

    signals = RetentionSignals(pin={"src/a.py"})
    runner.drive(root=root, task="看两个文件", ir=IR, mandate=IR["mandate"],
                 slot="v_lean", call=call, test_path="tests/test_a.py", max_turns=2,
                 context_budget=1, context_protected=0, retention=signals)
    assert "def a" in _line(seen[1], "delta")
    assert not any(line.startswith("omitted=") for line in seen[1].splitlines())


def test_compartment_pointer_expands_raw_transcript(tmp_path):
    root = _ws(tmp_path)
    archive = ContextArchive()
    e1 = archive.add("observation", "RAW-A", key="src/a.py")
    e2 = archive.add("observation", "RAW-B", key="src/b.py")
    archive.compact([e1, e2], tiers={t: f"summary-{t}" for t in TIERS},
                    importance=60, created=0)
    seen: list[str] = []

    def call(_s, u, _m):
        seen.append(u)
        return {"text": _need("§C1§")}

    runner.drive(root=root, task="取回压缩段", ir=IR, mandate=IR["mandate"],
                 slot="v_lean", call=call, test_path="tests/test_a.py", max_turns=2,
                 context_archive=archive)
    delta = _line(seen[1], "delta")
    assert "§C1§" in delta and "RAW-A" in delta and "RAW-B" in delta


def test_pressure_execute_band_shrinks_l3_budget(tmp_path):
    root = _ws(tmp_path)
    src_a = (root / "src/a.py").read_text(encoding="utf-8")
    src_b = (root / "src/b.py").read_text(encoding="utf-8")
    budget = estimate_tokens(src_a) + estimate_tokens(src_b)
    seen: list[str] = []

    def call(_s, u, _m):
        seen.append(u)
        return {"text": _need("src/a.py", "src/b.py"), "tokens_in": 90_000}

    runner.drive(
        root=root, task="看两个文件", ir=IR, mandate=IR["mandate"],
        slot="v_lean", call=call, test_path="tests/test_a.py", max_turns=2,
        context_budget=budget, context_protected=0, context_window=128_000,
        pressure_policy=PressurePolicy(protected_count=1),
    )
    assert "omitted=" in seen[1], "execute 带必须压低 L3 预算并显式 omitted"


def test_pressure_defer_keeps_both_expansions(tmp_path):
    root = _ws(tmp_path)
    src_a = (root / "src/a.py").read_text(encoding="utf-8")
    src_b = (root / "src/b.py").read_text(encoding="utf-8")
    budget = estimate_tokens(src_a) + estimate_tokens(src_b)
    seen: list[str] = []

    def call(_s, u, _m):
        seen.append(u)
        return {"text": _need("src/a.py", "src/b.py"), "tokens_in": 1_000}

    runner.drive(
        root=root, task="看两个文件", ir=IR, mandate=IR["mandate"],
        slot="v_lean", call=call, test_path="tests/test_a.py", max_turns=2,
        context_budget=budget, context_protected=0, context_window=128_000,
        pressure_policy=PressurePolicy(protected_count=1),
    )
    assert "omitted=" not in seen[1]
    assert "def a" in _line(seen[1], "delta") and "def b" in _line(seen[1], "delta")


def test_pressure_execute_lands_queued_drop_and_reports_pointer(tmp_path):
    root = _ws(tmp_path)
    archive = ContextArchive(protected_tokens=0)
    seen: list[str] = []

    def call(_s, u, _m):
        seen.append(u)
        if len(seen) == 1:
            return {"text": _need("src/a.py", "src/b.py"), "tokens_in": 0}
        return {"text": _need("src/a.py"), "tokens_in": 90_000}

    res = runner.drive(
        root=root, task="看两个文件", ir=IR, mandate=IR["mandate"],
        slot="v_lean", call=call, test_path="tests/test_a.py", max_turns=3,
        context_budget=1, context_protected=0, context_window=128_000,
        pressure_policy=PressurePolicy(protected_count=1),
        context_archive=archive,
    )
    assert archive.entry(1).state == "dropped"
    assert 1 in res.context_reclaimed
    assert "§E1§" in _line(seen[2], "omitted")
    assert archive.expand(1) == "def a():\n    return 'AAA'\n"


def test_pressure_force_drops_unprotected_expanded_entries(tmp_path):
    root = _ws(tmp_path)
    archive = ContextArchive(protected_tokens=0)
    seen: list[str] = []

    def call(_s, u, _m):
        seen.append(u)
        return {"text": _need("src/a.py", "src/b.py"), "tokens_in": 120_000}

    res = runner.drive(
        root=root, task="看两个文件", ir=IR, mandate=IR["mandate"],
        slot="v_lean", call=call, test_path="tests/test_a.py", max_turns=2,
        context_budget=32_000, context_protected=0, context_window=128_000,
        pressure_policy=PressurePolicy(protected_count=1),
        context_archive=archive,
    )
    assert archive.entry(1).state == "dropped"
    assert archive.entry(2).state == "live"
    assert 1 in res.context_reclaimed


def test_runner_records_prefix_hash_per_model_call(tmp_path):
    root = _ws(tmp_path)
    seen: list[str] = []

    def call(_s, u, _m):
        seen.append(u)
        return {"text": _need("src/a.py")}

    res = runner.drive(
        root=root, task="看 src/a.py", ir=IR, mandate=IR["mandate"],
        slot="v_lean", call=call, test_path="tests/test_a.py", max_turns=2,
    )
    assert len(res.context_prefix_hashes) == len(seen)
    assert len(res.context_prefix_reused) == len(seen)
    assert res.context_prefix_reused[0] is False
    assert all(len(h) == 12 for h in res.context_prefix_hashes)


def test_need_search_returns_snippet_and_tag_expands(tmp_path):
    root = _ws(tmp_path)
    archive = ContextArchive()
    archive.add("observation", "needle coupon", key="src/a.py")
    seen: list[str] = []

    def call(_s, u, _m):
        seen.append(u)
        if len(seen) == 1:
            return {"text": _search("needle")}
        if len(seen) == 2:
            return {"text": _need("§E1§")}
        return {"text": _need("src/a.py")}

    res = runner.drive(
        root=root, task="搜一下", ir=IR, mandate=IR["mandate"],
        slot="v_lean", call=call, test_path="tests/test_a.py", max_turns=3,
        context_archive=archive,
    )
    payload = json.loads(_line(seen[1], "search")[len("search="):])
    assert payload[0]["query"] == "needle"
    assert payload[0]["hits"][0]["pointer"] == "§E1§"
    assert "needle" in payload[0]["hits"][0]["snippet"]
    assert "needle coupon" in _line(seen[2], "delta")
    assert res.search_rounds == 1
