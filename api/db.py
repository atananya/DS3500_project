"""Shared SQLite connection used by every endpoint.
Tests can point at a different database with MEDICARE_DB_PATH or MEDICARE_DB."""
import os
import sqlite3
from pathlib import Path

DEFAULT_DB_PATH = Path(__file__).resolve().parent.parent / "data" / "medicare.db"


def get_db_path() -> Path:
    path = os.getenv("MEDICARE_DB_PATH") or os.getenv("MEDICARE_DB") or DEFAULT_DB_PATH
    return Path(path)


def get_connection() -> sqlite3.Connection:
    path = get_db_path()
    if not path.exists():
        raise FileNotFoundError(f"Database not found at {path}. Run: python data/load_data.py")
    conn = sqlite3.connect(path)
    conn.row_factory = sqlite3.Row
    return conn