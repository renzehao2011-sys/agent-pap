"""T7 v1.7.3：archive/compartment 的关键词检索与预算指针。"""
from __future__ import annotations

import pytest

from pap.context import ContextArchive, TIERS


def test_search_entries_and_compartment_hits():
    a = ContextArchive()
    e1 = a.add("observation", "coupon stack logic", key="src/a.py")
    e2 = a.add("observation", "refund flow", key="src/b.py")
    a.compact([e2], tiers={t: "warranty rules" for t in TIERS}, created=0)
    r = a.search("coupon")
    assert r.total == 1
    assert r.hits[0].pointer == a.pointer(e1)
    assert r.hits[0].kind == "entry"
    assert "coupon" in r.hits[0].snippet
    r2 = a.search("warranty")
    assert r2.total == 1
    assert r2.hits[0].pointer == "§C1§"
    assert r2.hits[0].kind == "compartment"


def test_search_requires_all_terms_and_budget_omits_pointers():
    a = ContextArchive()
    for i in range(3):
        a.add("observation", f"needle {i}")
    assert a.search("needle missing").total == 0
    r = a.search("needle", limit=10, budget_tokens=1)
    assert r.hits == ()
    assert r.total == 3
    assert set(r.omitted) == {"§E1§", "§E2§", "§E3§"}
    one = a.search("needle", limit=2, budget_tokens=1000)
    assert len(one.hits) == 2 and one.total == 3


def test_search_empty_query_fails_loud():
    a = ContextArchive()
    with pytest.raises(ValueError, match="检索词"):
        a.search("   ")
