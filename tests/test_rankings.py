import sqlite3

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from api import cache as cache_module
from api.routes import rankings

ROWS = [
    ("Alabama", 2022, 100, 1000.0, 10), ("Alabama", 2023, 150, 1800.0, 10),      # +50%
    ("Alaska", 2022, 200, 2000.0, 20), ("Alaska", 2023, 220, 2420.0, 20),        # +10%
    ("Arizona", 2022, 50, 500.0, 10), ("Arizona", 2023, 100, 1000.0, 40),        # +100%
    ("Arkansas", 2022, None, None, None), ("Arkansas", 2023, 80, 800.0, 8),      # suppressed
    ("California", 2022, 400, 4000.0, 40), ("California", 2023, 300, 3000.0, 30),  # -25%
]


@pytest.fixture
def client(tmp_path, monkeypatch):
    db_path = tmp_path / "test.db"
    conn = sqlite3.connect(db_path)
    conn.execute("""
        CREATE TABLE prescriptions (
            year INTEGER, geo_level TEXT, state TEXT, brand_name TEXT,
            total_claims REAL, total_cost REAL, total_beneficiaries REAL
        )
    """)
    conn.executemany(
        "INSERT INTO prescriptions VALUES (?, 'State', ?, 'Ozempic', ?, ?, ?)",
        [(year, state, claims, cost, benes) for state, year, claims, cost, benes in ROWS],
    )
    # A national row and another drug, which must never appear in Ozempic state rankings.
    conn.execute("INSERT INTO prescriptions VALUES (2022, 'National', 'National', 'Ozempic', 1000, 1, 1)")
    conn.execute("INSERT INTO prescriptions VALUES (2023, 'National', 'National', 'Ozempic', 9000, 1, 1)")
    conn.execute("INSERT INTO prescriptions VALUES (2022, 'State', 'Alabama', 'Trulicity', 1, 1, 1)")
    conn.execute("INSERT INTO prescriptions VALUES (2023, 'State', 'Alabama', 'Trulicity', 9, 1, 1)")
    conn.commit()
    conn.close()

    monkeypatch.setenv("MEDICARE_DB_PATH", str(db_path))
    cache_module.cache.clear()

    app = FastAPI()
    app.include_router(rankings.router)
    app.include_router(cache_module.router)
    return TestClient(app)


def get(client, **overrides):
    params = {"drug": "Ozempic", "start_year": 2022, "end_year": 2023, "metric": "claims", "n": 10}
    params.update(overrides)
    return client.get("/rankings", params=params)


def test_returns_exactly_n_states_sorted_by_growth(client):
    resp = get(client, n=2)
    assert resp.status_code == 200
    assert [r["state"] for r in resp.json()] == ["Arizona", "Alabama"]


def test_percent_change_is_computed_correctly(client):
    alabama = next(r for r in get(client).json() if r["state"] == "Alabama")
    assert alabama == {"state": "Alabama", "start_value": 100.0,
                       "end_value": 150.0, "pct_change": 50.0}


def test_skips_suppressed_states_and_national_row(client):
    states = [r["state"] for r in get(client, n=60).json()]
    assert states == ["Arizona", "Alabama", "Alaska", "California"]


def test_ratio_metric_uses_per_beneficiary_values(client):
    arizona = next(r for r in get(client, metric="claims_per_bene").json()
                   if r["state"] == "Arizona")
    assert arizona["start_value"] == 5.0    # 50 claims / 10 beneficiaries
    assert arizona["end_value"] == 2.5      # 100 claims / 40 beneficiaries
    assert arizona["pct_change"] == -50.0


def test_drug_name_is_case_insensitive(client):
    assert get(client, drug="ozempic").json() == get(client, drug="OZEMPIC").json()


@pytest.mark.parametrize("overrides, message", [
    ({"start_year": 2023, "end_year": 2022}, "earlier than end_year"),
    ({"start_year": 2023, "end_year": 2023}, "earlier than end_year"),
    ({"drug": "Tylenol"}, "Unknown drug"),
    ({"end_year": 2030}, "No data for year"),
    ({"metric": "profit"}, "Unknown metric"),
    ({"n": 0}, "n must be between"),
    ({"n": 61}, "n must be between"),
])
def test_invalid_input_returns_400_with_message(client, overrides, message):
    resp = get(client, **overrides)
    assert resp.status_code == 400
    assert message in resp.json()["detail"]


def test_missing_database_returns_503(client, monkeypatch, tmp_path):
    monkeypatch.setenv("MEDICARE_DB_PATH", str(tmp_path / "nope.db"))
    assert get(client).status_code == 503


def test_repeated_request_is_served_from_cache(client):
    get(client)
    get(client)
    stats = client.get("/cache/stats").json()
    assert stats["misses"] == 1
    assert stats["hits"] == 1


def test_different_parameters_use_different_cache_entries(client):
    get(client, n=2)
    get(client, n=3)
    stats = client.get("/cache/stats").json()
    assert stats["entries"] == 2
    assert stats["hits"] == 0


def test_errors_are_not_cached(client):
    get(client, drug="Tylenol")
    get(client, drug="Tylenol")
    assert client.get("/cache/stats").json()["entries"] == 0


def test_cache_clear_endpoint(client):
    get(client)
    client.post("/cache/clear")
    assert client.get("/cache/stats").json()["entries"] == 0