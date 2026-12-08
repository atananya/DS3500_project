"""Shared test setup: start every test with an empty response cache,
so one test's cached answers can't leak into another test."""
import pytest

from api.cache import cache


@pytest.fixture(autouse=True)
def empty_cache():
    cache.clear()
    yield
    cache.clear()