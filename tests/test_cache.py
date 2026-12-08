import pytest

import sqlite3

from api import cache as cache_module
from api.cache import MISSING, TTLCache, cached, make_key


class FakeClock:
    """Lets tests move time forward without sleeping."""

    def __init__(self):
        self.now = 0.0

    def __call__(self):
        return self.now


def test_key_ignores_parameter_order():
    assert make_key("rankings", {"drug": "Ozempic", "n": 5}) == \
        make_key("rankings", {"n": 5, "drug": "Ozempic"})


def test_key_differs_when_a_parameter_differs():
    assert make_key("rankings", {"n": 5}) != make_key("rankings", {"n": 6})
    assert make_key("rankings", {"n": 5}) != make_key("trends", {"n": 5})


def test_key_handles_list_parameters():
    assert make_key("trends", {"drugs": ["Ozempic", "Wegovy"]}) == \
        make_key("trends", {"drugs": ["Ozempic", "Wegovy"]})


def test_get_returns_value_before_ttl_and_missing_after():
    clock = FakeClock()
    cache = TTLCache(ttl_seconds=10, clock=clock)
    cache.set("k", [1, 2, 3])
    clock.now = 9.9
    assert cache.get("k") == [1, 2, 3]
    clock.now = 10.0
    assert cache.get("k") is MISSING
    assert cache.stats()["entries"] == 0


def test_hits_and_misses_are_counted():
    cache = TTLCache(ttl_seconds=60)
    cache.get("absent")
    cache.set("k", "v")
    cache.get("k")
    cache.get("k")
    assert cache.stats()["hits"] == 2
    assert cache.stats()["misses"] == 1


def test_oldest_entry_is_evicted_past_max_entries():
    cache = TTLCache(ttl_seconds=60, max_entries=2)
    cache.set("a", 1)
    cache.set("b", 2)
    cache.set("c", 3)
    assert cache.get("a") is MISSING
    assert cache.get("b") == 2
    assert cache.get("c") == 3


def test_changing_a_returned_value_does_not_change_the_cache():
    cache = TTLCache(ttl_seconds=60)
    cache.set("k", [{"state": "Alabama"}])
    result = cache.get("k")
    result[0]["state"] = "changed"
    assert cache.get("k") == [{"state": "Alabama"}]


def test_clear_empties_cache_and_resets_counts():
    cache = TTLCache(ttl_seconds=60)
    cache.set("k", 1)
    cache.get("k")
    cache.clear()
    assert cache.stats() == {"entries": 0, "hits": 0, "misses": 0, "ttl_seconds": 60}


def test_ttl_must_be_positive():
    with pytest.raises(ValueError):
        TTLCache(ttl_seconds=0)

def test_key_ignores_non_request_values_like_db_connections():
    conn_a = sqlite3.connect(":memory:")
    conn_b = sqlite3.connect(":memory:")
    assert make_key("states", {"drug": "Ozempic", "conn": conn_a}) == \
        make_key("states", {"drug": "Ozempic", "conn": conn_b})


def test_cached_endpoint_runs_once_for_repeated_request():
    cache_module.cache.clear()
    calls = []

    @cached("demo")
    def endpoint(drug, conn=None):
        calls.append(drug)
        return [{"drug": drug}]

    assert endpoint(drug="Ozempic", conn=sqlite3.connect(":memory:")) == [{"drug": "Ozempic"}]
    assert endpoint(drug="Ozempic", conn=sqlite3.connect(":memory:")) == [{"drug": "Ozempic"}]
    assert calls == ["Ozempic"]