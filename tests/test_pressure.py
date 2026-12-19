"""T7 v1.7.2：压力读数、阈值、保护窗口与计数下限。"""
from __future__ import annotations

from pap import pressure as P
from pap.context import ContextArchive


def test_pressure_bands_and_unknown_window():
    r = P.pressure(64999, 100_000)
    assert r.band == "defer" and r.percent == 65.0
    r = P.pressure(65000, 100_000)
    assert r.band == "execute" and r.reason == "execute-threshold"
    r = P.pressure(85000, 100_000)
    assert r.band == "force" and r.reason == "force-threshold"
    assert P.pressure(None, 100_000).band == "defer"
    assert P.pressure(None, 100_000).reason == "no-usage"
    unknown = P.pressure(83_200, None)
    assert not unknown.known_window
    assert unknown.window == P.DEFAULT_POLICY.assumed_window
    assert unknown.band == "execute"


def test_protection_window_clamps_5pct():
    assert P.protection_window_tokens(100_000) == 8_000
    assert P.protection_window_tokens(200_000) == 10_000
    assert P.protection_window_tokens(2_000_000) == 64_000
    assert P.protection_window_tokens(0) is None
    assert P.protection_window_tokens(None) is None


def test_protected_ids_has_count_floor():
    a = ContextArchive(protected_tokens=0)
    ids = [a.add("x", f"v{i}") for i in range(4)]
    assert a.protected_ids() == {ids[-1]}
    assert a.protected_ids(min_count=3) == set(ids[-3:])
    assert a.protected_ids(min_count=4) == set(ids)
