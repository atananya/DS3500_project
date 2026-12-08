"""
Build data/medicare.db from the CMS "Medicare Part D Prescribers by Geography and Drug" dataset.
Owner: Coco

Steps:
  1. Download one CSV per data year from CMS and save it in data/raw/ with the year at the end of the name,
     for example data/raw/2022.csv or data/raw/data_raw_2022.csv
  2. From the repo root, run:  python data/load_data.py

Output:
  data/medicare.db  -> table "prescriptions" (GLP-1 rows only, all years)
  data/sample.csv   -> small subset for teammates to develop against
"""
import logging
import sqlite3
import sys
from pathlib import Path

import pandas as pd

logger = logging.getLogger(__name__)

DATA_DIR = Path(__file__).resolve().parent
RAW_DIR = DATA_DIR / "raw"
DB_PATH = DATA_DIR / "medicare.db"
SAMPLE_PATH = DATA_DIR / "sample.csv"

# GLP-1 active ingredients. Matching on the generic name catches every brand
# (Ozempic, Wegovy, Rybelsus, Mounjaro, Zepbound, Trulicity, Victoza, Saxenda, Byetta, ...).
GLP1_GENERICS = ["semaglutide", "tirzepatide", "dulaglutide", "liraglutide", "exenatide", "lixisenatide"]

# CMS column name -> our column name. Check these against the CMS data dictionary if a year fails.
COLUMNS = {
    "Prscrbr_Geo_Lvl": "geo_level",   # "National" or "State"
    "Prscrbr_Geo_Desc": "state",      # state name, or "National"
    "Brnd_Name": "drug",
    "Gnrc_Name": "generic",
    "Tot_Prscrbrs": "prescribers",
    "Tot_Clms": "claims",
    "Tot_Drug_Cst": "spending",
    "Tot_Benes": "beneficiaries",     # blank when CMS suppresses small counts
}
TEXT_COLS = ["geo_level", "state", "drug", "generic"]
NUMERIC_COLS = ["prescribers", "claims", "spending", "beneficiaries"]


def year_from_filename(path: Path) -> int:
    """The file name must end with the year: 2022.csv or data_raw_2022.csv -> 2022"""
    last_four = path.stem[-4:]
    if not last_four.isdigit():
        raise ValueError(f"File name '{path.name}' should end with the year, like 2022.csv or data_raw_2022.csv")
    return int(last_four)


def is_glp1(generic_name) -> bool:
    if pd.isna(generic_name):
        return False
    name = generic_name.lower()
    for ingredient in GLP1_GENERICS:
        if ingredient in name:
            return True
    return False


def clean(df: pd.DataFrame, year: int) -> pd.DataFrame:
    """Keep GLP-1 rows, tidy text, turn blanks into missing values (not 0), add the year."""
    df = df[df["generic"].apply(is_glp1)].copy()

    for col in TEXT_COLS:
        df[col] = df[col].str.strip()
    for col in NUMERIC_COLS:
        # Suppressed or blank cells become NaN, which SQLite stores as NULL.
        # Never fill with 0: a suppressed count is "unknown", not "zero".
        df[col] = pd.to_numeric(df[col].str.replace(",", ""), errors="coerce")

    df = df.dropna(subset=["drug", "state"])
    df["year"] = year
    return df


def load_year(path: Path) -> pd.DataFrame:
    year = year_from_filename(path)
    df = pd.read_csv(path, dtype=str, low_memory=False)

    missing = [col for col in COLUMNS if col not in df.columns]
    if missing:
        raise ValueError(f"{path.name} is missing columns {missing}. Found: {list(df.columns)}")

    df = df[list(COLUMNS)].rename(columns=COLUMNS)
    return clean(df, year)


def build_database(frames: list, db_path: Path = DB_PATH) -> pd.DataFrame:
    df = pd.concat(frames, ignore_index=True)
    conn = sqlite3.connect(db_path)
    df.to_sql("prescriptions", conn, if_exists="replace", index=False)
    conn.close()
    return df


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")

    files = sorted(RAW_DIR.glob("*.csv"))
    if not files:
        logger.error("No CSVs found in %s. Download one per year from CMS and name them like 2022.csv", RAW_DIR)
        sys.exit(1)

    frames = []
    for path in files:
        try:
            df = load_year(path)
        except ValueError as err:
            logger.error("Skipping %s: %s", path.name, err)
            continue
        logger.info("%s: %d GLP-1 rows", path.name, len(df))
        frames.append(df)

    if not frames:
        logger.error("No files could be loaded, so no database was built.")
        sys.exit(1)

    df = build_database(frames)
    logger.info("Wrote %d rows to %s", len(df), DB_PATH)
    logger.info("Years: %s", sorted(df["year"].unique().tolist()))
    logger.info("Drugs: %s", sorted(df["drug"].unique().tolist()))

    sample = df[df["state"].isin(["National", "Massachusetts", "California", "Texas", "Florida"])]
    sample.to_csv(SAMPLE_PATH, index=False)
    logger.info("Wrote %d rows to %s", len(sample), SAMPLE_PATH)


if __name__ == "__main__":
    main()