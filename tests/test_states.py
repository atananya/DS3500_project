"""Tests for GET /states (member B). Run from repo root:  pytest tests/test_states.py -v
Uses a tiny in-memory DB, so it works without the real medicare.db."""
import sqlite3

import pytest
from fastapi.testclient import TestClient

from api.main import app
from api.routes.states import get_db

ROWS = [
    # geo_lvl, state, drug, year, claims, cost, benes
    ("State", "Ohio", "Ozempic", 2023, 1000, 900000.0, 200),
    ("State", "Ohio", "Ozempic", 2023, 500, 450000.0, 100),   # 2nd row same state
    ("State", "Texas", "Ozempic", 2023, 3000, 2700000.0, 500),
    ("State", "Vermont", "Ozempic", 2023, 40, 36000.0, None),  # suppressed benes
    ("National", "National", "Ozempic", 2023, 99999, 1.0, 1),
    ("State", "Ohio", "Trulicity", 2022, 800, 600000.0, 150),
]


@pytest.fixture
def client():
    conn = sqlite3.connect(":memory:", check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute(
        "CREATE TABLE prescriptions (geo_level TEXT, state TEXT, drug TEXT, year INTEGER, "
        "claims INTEGER, spending REAL, beneficiaries REAL)"
    )
    conn.executemany("INSERT INTO prescriptions (geo_level, state, drug, year, claims, spending, beneficiaries) VALUES (?,?,?,?,?,?,?)", ROWS)

    app.dependency_overrides[get_db] = lambda: conn
    yield TestClient(app)
    app.dependency_overrides.clear()
    conn.close()


def test_one_value_per_state(client):
    r = client.get("/states", params={"drug": "Ozempic", "year": 2023, "metric": "claims_per_bene"})
    assert r.status_code == 200
    states = [row["state"] for row in r.json()]
    assert len(states) == len(set(states))          # no duplicates
    assert "National" not in states                 # state level only
    assert set(states) == {"Ohio", "Texas"}         # Vermont suppressed for per-bene
    ohio = next(row for row in r.json() if row["state"] == "Ohio")
    assert ohio["value"] == 5.0                     # (1000+500)/(200+100)


def test_bad_year_returns_400(client):
    r = client.get("/states", params={"drug": "Ozempic", "year": 1999})
    assert r.status_code == 400
    assert "year" in r.json()["detail"].lower()


def test_unknown_drug_returns_400(client):
    r = client.get("/states", params={"drug": "Tylenol", "year": 2023})
    assert r.status_code == 400


def test_bad_metric_returns_400(client):
    r = client.get("/states", params={"drug": "Ozempic", "year": 2023, "metric": "vibes"})
    assert r.status_code == 400


def test_drug_case_insensitive(client):
    r = client.get("/states", params={"drug": "ozempic", "year": 2023, "metric": "total_cost"})
    assert r.status_code == 200
    assert {row["state"] for row in r.json()} == {"Ohio", "Texas", "Vermont"}


def test_valid_inputs_no_data_returns_404(client):
    # Trulicity exists and 2023 exists, but there's no Trulicity row for 2023
    r = client.get("/states", params={"drug": "Trulicity", "year": 2023})
    assert r.status_code == 404
