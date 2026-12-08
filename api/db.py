"""Shared SQLite connection. Set the MEDICARE_DB environment variable to use another database (tests do this)."""
import os
import sqlite3
from pathlib import Path

DEFAULT_DB = Path(__file__).resolve().parent.parent / "data" / "medicare.db"


def get_db_path() -> Path:
    return Path(os.environ.get("MEDICARE_DB", DEFAULT_DB))


def get_connection() -> sqlite3.Connection:
    path = get_db_path()
    if not path.exists():
        raise RuntimeError(f"Database not found at {path}. Run: python data/load_data.py")
    return sqlite3.connect(path)
