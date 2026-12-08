"""GET /costs: cost per claim, cost per beneficiary and share of GLP-1 spending for each drug (member C: Shloka)."""
import logging
import sqlite3

from fastapi import APIRouter, Depends, HTTPException, Query

from api.cache import cached
from api.db import get_connection
from api.validation import TABLE, validate_state, validate_year

logger = logging.getLogger(__name__)
router = APIRouter()


def get_db():
    """One connection per request, rows readable by column name. Tests override this."""
    conn = get_connection()
    conn.row_factory = sqlite3.Row
    try:
        yield conn
    finally:
        conn.close()


@router.get("/costs")
@cached("costs")
def get_costs(
    year: int = Query(..., description="Data year, e.g. 2024"),
    state: str | None = Query(None, description="State name or code (e.g. Massachusetts or MA). Omit for national totals."),
    db: sqlite3.Connection = Depends(get_db),
):
    """One row per drug for the year, in the state or nationally if no state is given.

    cost_per_bene is None where CMS suppressed the beneficiary count (fewer than 11 people).
    Rows are sorted by share of spending, largest first; shares add up to 100.
    """
    logger.info("GET /costs year=%s state=%s", year, state)
    year = validate_year(db, year)
    if state:
        state = validate_state(db, state)
        where, params = "geo_level = 'State' AND state = ?", (year, state)
    else:
        where, params = "geo_level = 'National'", (year,)

    rows = db.execute(
        f"SELECT drug, claims, spending, beneficiaries FROM {TABLE} WHERE year = ? AND {where}", params
    ).fetchall()
    rows = [r for r in rows if r["spending"] is not None and r["spending"] > 0]
    if not rows:
        raise HTTPException(status_code=404, detail=f"No GLP-1 data for {year} {'in ' + state if state else 'nationally'}")

    total = sum(r["spending"] for r in rows)
    result = [
        {
            "drug": r["drug"],
            "cost_per_claim": round(r["spending"] / r["claims"], 2) if r["claims"] else None,
            "cost_per_bene": round(r["spending"] / r["beneficiaries"], 2) if r["beneficiaries"] else None,
            "share_pct": round(100 * r["spending"] / total, 2),
        }
        for r in rows
    ]
    return sorted(result, key=lambda row: row["share_pct"], reverse=True)
