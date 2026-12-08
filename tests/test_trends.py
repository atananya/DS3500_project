"""Tests for GET /trends and GET /options (Coco).
Run from the repo root:  python -m pytest tests/test_trends.py -v

The tests build their own small database, so they give the same results on any computer
and don't need the real CMS data.
"""
import os
import sqlite3
from pathlib import Path

from fastapi import FastAPI
from fastapi.testclient import TestClient

from api.routes import options, trends

TEST_DB = Path(__file__).resolve().parent / "test_trends.db"

ROWS = [
    # year, geo_level, state, drug, generic, prescribers, claims, spending, beneficiaries
    (2021, "National", "National", "Ozempic", "Semaglutide", 100, 1000, 900000.0, 400),
    (2022, "National", "National", "Ozempic", "Semaglutide", 120, 1500, 1400000.0, 600),
    (2023, "National", "National", "Ozempic", "Semaglutide", 150, 3000, 2900000.0, None),  # suppressed
    (2021, "National", "National", "Trulicity", "Dulaglutide", 90, 2000, 1800000.0, 700),
    (2022, "National", "National", "Trulicity", "Dulaglutide", 95, 2200, 2000000.0, 750),
    (2022, "State", "Massachusetts", "Ozempic", "Semaglutide", 5, 50, 45000.0, 20),
]

# Build the test database once, before any test runs.
if TEST_DB.exists():
    TEST_DB.unlink()
conn = sqlite3.connect(TEST_DB)
conn.execute("""CREATE TABLE prescriptions (year INTEGER, geo_level TEXT, state TEXT, drug TEXT,
                generic TEXT, prescribers REAL, claims REAL, spending REAL, beneficiaries REAL)""")
conn.executemany("INSERT INTO prescriptions VALUES (?,?,?,?,?,?,?,?,?)", ROWS)
conn.commit()
conn.close()

os.environ["MEDICARE_DB"] = str(TEST_DB)   # api/db.py reads this instead of the real database

app = FastAPI()
app.include_router(trends.router)
app.include_router(options.router)
client = TestClient(app)


def test_valid_drug_returns_one_row_per_year():
    resp = client.get("/trends", params={"drugs": "Ozempic", "metric": "claims"})
    assert resp.status_code == 200
    data = resp.json()
    assert [row["year"] for row in data] == [2021, 2022, 2023]   # one row per year, national only
    assert data[0]["pct_change"] is None                        # first year has nothing to compare to
    assert data[1]["pct_change"] == 50.0                        # 1000 -> 1500
    assert data[2]["pct_change"] == 100.0                       # 1500 -> 3000


def test_unknown_drug_returns_400():
    resp = client.get("/trends", params={"drugs": "NotARealDrug"})
    assert resp.status_code == 400
    assert "notarealdrug" in resp.json()["detail"].lower()


def test_bad_metric_returns_400():
    resp = client.get("/trends", params={"drugs": "Ozempic", "metric": "profit"})
    assert resp.status_code == 400


def test_multiple_drugs_and_any_capitalization():
    resp = client.get("/trends", params={"drugs": ["ozempic", "TRULICITY"], "metric": "spending"})
    assert resp.status_code == 200
    assert {row["drug"] for row in resp.json()} == {"Ozempic", "Trulicity"}


def test_suppressed_value_gives_null_pct_change():
    data = client.get("/trends", params={"drugs": "Ozempic", "metric": "beneficiaries"}).json()
    assert data[2]["value"] is None
    assert data[2]["pct_change"] is None


def test_options_lists_dropdown_values():
    data = client.get("/options").json()
    assert data["years"] == [2021, 2022, 2023]
    assert data["states"] == ["Massachusetts"]
    assert "Ozempic" in data["drugs"]
