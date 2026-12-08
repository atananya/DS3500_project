import os
import sqlite3
from pathlib import Path

DEFAULT_DB_PATH = Path(__file__).resolve().parent.parent / "data" / "medicare.db"


def get_connection():
    """Open a connection to the database; MEDICARE_DB_PATH overrides the path."""
    path = Path(os.getenv("MEDICARE_DB_PATH", str(DEFAULT_DB_PATH)))
    if not path.exists():
        raise FileNotFoundError(
            f"Database not found at {path}. Run `python data/load_data.py` first."
        )
    conn = sqlite3.connect(path)
    conn.row_factory = sqlite3.Row
    return conn