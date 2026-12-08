"""GET /states — one metric value per state for a given drug and year (member B)."""
import sqlite3

from fastapi import APIRouter, Depends, HTTPException, Query

from api.cache import cached
from api.db import get_connection

router = APIRouter()

# ---- Match these to the table/columns in A's medicare.db -------------------
# Check with:  sqlite3 data/medicare.db ".schema"
TABLE = "prescriptions"
COL_GEO_LVL = "geo_level"      # 'State' / 'National'
COL_STATE = "state"
COL_DRUG = "drug"              # brand name, e.g. 'Ozempic'
COL_YEAR = "year"
COL_CLAIMS = "claims"
COL_COST = "spending"
COL_BENES = "beneficiaries"
# ---------------------------------------------------------------------------

def get_db():
    """FastAPI dependency wrapping Coco's get_connection()."""
    conn = get_connection()
    conn.row_factory = sqlite3.Row
    try:
        yield conn
    finally:
        conn.close()


# metric name -> (numerator column, denominator column or None)
METRICS = {
    "claims_per_bene": (COL_CLAIMS, COL_BENES),
    "cost_per_bene": (COL_COST, COL_BENES),
    "cost_per_claim": (COL_COST, COL_CLAIMS),
    "total_cost": (COL_COST, None),
}


def _check_inputs(conn, drug: str, year: int, metric: str) -> str:
    """Return the drug name as stored in the DB; raise 400 on bad input.
    (Swap these for C's api/validation.py helpers once that's merged.)"""
    if metric not in METRICS:
        raise HTTPException(400, f"Invalid metric '{metric}'. Choose one of: {', '.join(METRICS)}")

    years = {r[0] for r in conn.execute(f"SELECT DISTINCT {COL_YEAR} FROM {TABLE}")}
    if year not in years:
        raise HTTPException(400, f"Invalid year {year}. Available: {sorted(years)}")

    row = conn.execute(
        f"SELECT {COL_DRUG} FROM {TABLE} WHERE LOWER(TRIM({COL_DRUG})) = LOWER(TRIM(?)) LIMIT 1",
        (drug,),
    ).fetchone()
    if row is None:
        raise HTTPException(400, f"Unknown drug '{drug}'")
    return row[0]


@router.get("/states")
@cached("states")
def get_states(
    drug: str = Query(..., description="Brand name, e.g. Ozempic"),
    year: int = Query(..., description="Data year, e.g. 2023"),
    metric: str = Query("claims_per_bene", description=f"One of {list(METRICS)}"),
    conn: sqlite3.Connection = Depends(get_db),
):
    drug_name = _check_inputs(conn, drug, year, metric)
    num, den = METRICS[metric]

    if den is None:
        value_sql = f"SUM({num})"
        extra_where = f"AND {num} IS NOT NULL"
    else:
        # Only rows where both parts exist (CMS suppresses small counts),
        # so a blank denominator doesn't inflate the ratio.
        value_sql = f"1.0 * SUM({num}) / NULLIF(SUM({den}), 0)"
        extra_where = f"AND {num} IS NOT NULL AND {den} IS NOT NULL"

    sql = f"""
        SELECT {COL_STATE} AS state, {value_sql} AS value
        FROM {TABLE}
        WHERE LOWER({COL_GEO_LVL}) = 'state'
          AND {COL_DRUG} = ?
          AND {COL_YEAR} = ?
          {extra_where}
        GROUP BY {COL_STATE}
        HAVING value IS NOT NULL
        ORDER BY state
    """
    rows = conn.execute(sql, (drug_name, year)).fetchall()
    if not rows:
        raise HTTPException(404, f"No state data for {drug_name} in {year}")

    return [{"state": r["state"], "value": round(r["value"], 2)} for r in rows]
