"""Tests for GET /costs and the shared validation (member C: Shloka). Run: pytest tests/test_costs.py -v"""
import sqlite3
from pathlib import Path

import pandas as pd
import pytest
from fastapi.testclient import TestClient

from api.main import app
from api.routes.costs import get_db

SAMPLE_CSV = Path(__file__).resolve().parents[1] / "data" / "sample.csv"

# Small made-up table: easy numbers to check by hand.
ROWS = [
    # geo_level, state, drug, year, claims, spending, beneficiaries
    ("National", "National", "Ozempic", 2023, 100, 3000.0, 20),
    ("National", "National", "Trulicity", 2023, 50, 1000.0, 10),
    ("State", "Massachusetts", "Ozempic", 2023, 10, 300.0, 4),
    ("State", "Massachusetts", "Byetta", 2023, 4, 100.0, None),  # beneficiaries suppressed by CMS
    ("State", "Ohio", "Ozempic", 2015, 0, 0.0, None),  # a year that exists but has no spending
]


def use_database(path):
    def connect():
        conn = sqlite3.connect(path, check_same_thread=False)
        conn.row_factory = sqlite3.Row
        try:
            yield conn
        finally:
            conn.close()
    app.dependency_overrides[get_db] = connect
    return TestClient(app)


@pytest.fixture
def client(tmp_path):
    path = tmp_path / "test.db"
    with sqlite3.connect(path) as conn:
        conn.execute("CREATE TABLE prescriptions (geo_level TEXT, state TEXT, drug TEXT, year INTEGER, "
                     "claims INTEGER, spending REAL, beneficiaries REAL)")
        conn.executemany("INSERT INTO prescriptions VALUES (?, ?, ?, ?, ?, ?, ?)", ROWS)
    yield use_database(path)
    app.dependency_overrides.clear()


def test_shares_sum_to_100(client):
    response = client.get("/costs", params={"year": 2023})
    assert response.status_code == 200
    assert sum(row["share_pct"] for row in response.json()) == pytest.approx(100, abs=0.05)


def test_invalid_state_returns_400(client):
    response = client.get("/costs", params={"year": 2023, "state": "ZZ"})
    assert response.status_code == 400
    assert "Invalid state" in response.json()["detail"]


def test_costs_are_spending_divided_by_claims_and_beneficiaries(client):
    rows = client.get("/costs", params={"year": 2023}).json()
    assert rows == [  # national by default, biggest share first
        {"drug": "Ozempic", "cost_per_claim": 30.0, "cost_per_bene": 150.0, "share_pct": 75.0},
        {"drug": "Trulicity", "cost_per_claim": 20.0, "cost_per_bene": 100.0, "share_pct": 25.0},
    ]


@pytest.mark.parametrize("state", ["Massachusetts", "massachusetts", "MA", " ma "])
def test_state_by_name_or_code_and_suppressed_beneficiaries(client, state):
    rows = {r["drug"]: r for r in client.get("/costs", params={"year": 2023, "state": state}).json()}
    assert set(rows) == {"Ozempic", "Byetta"}
    assert rows["Byetta"]["cost_per_bene"] is None  # can't divide by a hidden count
    assert rows["Byetta"]["cost_per_claim"] == 25.0


@pytest.mark.parametrize("params", [{"year": 1999}, {"year": "abc"}, {}])
def test_bad_or_missing_year_returns_400(client, params):
    assert client.get("/costs", params=params).status_code == 400


def test_valid_query_with_no_data_returns_404(client):
    response = client.get("/costs", params={"year": 2015, "state": "OH"})
    assert response.status_code == 404


def test_real_sample_shares_sum_to_100_everywhere(tmp_path):
    """On the real CMS sample (data/sample.csv): every year, nationally and in each state, adds up to 100%."""
    df = pd.read_csv(SAMPLE_CSV)
    path = tmp_path / "sample.db"
    with sqlite3.connect(path) as conn:
        df.to_sql("prescriptions", conn, index=False)
    client = use_database(path)
    try:
        checked = 0
        for (geo, state, year), _ in df.groupby(["geo_level", "state", "year"]):
            params = {"year": int(year)} if geo == "National" else {"year": int(year), "state": state}
            response = client.get("/costs", params=params)
            if response.status_code == 404:
                continue
            assert sum(r["share_pct"] for r in response.json()) == pytest.approx(100, abs=0.1), params
            checked += 1
        assert checked > 0
    finally:
        app.dependency_overrides.clear()
