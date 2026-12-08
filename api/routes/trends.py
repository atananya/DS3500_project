"""GET /trends - national totals by year for selected drugs, with year-over-year % change. Owner: Coco."""
import logging

import pandas as pd
from fastapi import APIRouter, HTTPException, Query

from api.cache import cached
from api.db import get_connection

logger = logging.getLogger(__name__)
router = APIRouter()

# Metric name the API accepts -> column in the prescriptions table.
METRICS = {"claims": "claims", "spending": "spending", "beneficiaries": "beneficiaries"}


def get_known_drugs(conn) -> dict:
    """Map lowercase name -> name as stored, so 'ozempic' finds 'Ozempic'."""
    names = pd.read_sql_query("SELECT DISTINCT drug FROM prescriptions", conn)["drug"]
    known = {}
    for name in names:
        known[name.lower()] = name
    return known


def add_pct_change(df: pd.DataFrame) -> pd.DataFrame:
    """df has columns drug, year, value. Adds pct_change vs the same drug's previous year."""
    df = df.sort_values(["drug", "year"])
    df["pct_change"] = df.groupby("drug")["value"].pct_change(fill_method=None) * 100
    # Previous year of 0 gives infinity; treat it as "no % change available".
    df["pct_change"] = df["pct_change"].replace([float("inf"), float("-inf")], float("nan"))
    df["pct_change"] = df["pct_change"].round(2)
    return df


def to_records(df: pd.DataFrame) -> list:
    """DataFrame -> list of dicts for JSON. Missing values (NaN) become None, which JSON shows as null."""
    records = df.to_dict(orient="records")
    for row in records:
        for key in ["value", "pct_change"]:
            if pd.isna(row[key]):
                row[key] = None
    return records


# When D's cache is merged, wrap this endpoint with it, keyed on ("trends", sorted drugs, metric).
# When C's validation is merged, swap the drug and metric checks for the shared helpers.
@router.get("/trends")
@cached("trends")
def get_trends(
    drugs: list[str] = Query(..., description="One or more brand names, e.g. ?drugs=Ozempic&drugs=Trulicity"),
    metric: str = Query("claims", description="claims, spending or beneficiaries"),
):
    logger.info("GET /trends drugs=%s metric=%s", drugs, metric)

    metric = metric.strip().lower()
    if metric not in METRICS:
        logger.warning("Rejected /trends: unknown metric %s", metric)
        raise HTTPException(status_code=400, detail=f"Unknown metric '{metric}'. Choose from: {', '.join(METRICS)}")

    requested = []
    for drug in drugs:
        name = drug.strip().lower()
        if name and name not in requested:
            requested.append(name)
    if not requested:
        raise HTTPException(status_code=400, detail="Choose at least one drug.")

    conn = get_connection()
    try:
        known = get_known_drugs(conn)
        unknown = [name for name in requested if name not in known]
        if unknown:
            logger.warning("Rejected /trends: unknown drugs %s", unknown)
            raise HTTPException(
                status_code=400,
                detail=f"Unknown drug(s): {', '.join(unknown)}. See GET /options for valid names.",
            )
        names = [known[name] for name in requested]

        col = METRICS[metric]  # safe: comes from our own dictionary, never straight from user text
        placeholders = ",".join(["?"] * len(names))
        query = f"""
            SELECT drug, year, SUM({col}) AS value
            FROM prescriptions
            WHERE geo_level = 'National' AND drug IN ({placeholders})
            GROUP BY drug, year
        """
        df = pd.read_sql_query(query, conn, params=names)
    finally:
        conn.close()

    if df.empty:
        logger.info("/trends found no data for %s", names)
        raise HTTPException(status_code=404, detail="No national data for the selected drug(s).")

    df = add_pct_change(df)
    logger.info("/trends returning %d rows", len(df))
    return to_records(df)
