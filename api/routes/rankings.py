import sqlite3
from contextlib import closing

from fastapi import APIRouter, HTTPException, Query

from api.cache import cached
from api.db import get_connection

router = APIRouter(tags=["rankings"])

TABLE = "prescriptions"
COL_YEAR = "year"              
COL_GEO_LEVEL = "geo_level"    
COL_STATE = "state" 
COL_DRUG = "drug"
STATE_LEVEL = "State"

METRICS = {
    "claims": ("claims", None),
    "spending": ("spending", None),
    "beneficiaries": ("beneficiaries", None),
    "claims_per_bene": ("claims", "beneficiaries"),
    "cost_per_claim": ("spending", "claims"),
}
MAX_N = 51

US_STATES = {
    "Alabama", "Alaska", "Arizona", "Arkansas", "California", "Colorado",
    "Connecticut", "Delaware", "District of Columbia", "Florida", "Georgia",
    "Hawaii", "Idaho", "Illinois", "Indiana", "Iowa", "Kansas", "Kentucky",
    "Louisiana", "Maine", "Maryland", "Massachusetts", "Michigan", "Minnesota",
    "Mississippi", "Missouri", "Montana", "Nebraska", "Nevada", "New Hampshire",
    "New Jersey", "New Mexico", "New York", "North Carolina", "North Dakota",
    "Ohio", "Oklahoma", "Oregon", "Pennsylvania", "Rhode Island",
    "South Carolina", "South Dakota", "Tennessee", "Texas", "Utah", "Vermont",
    "Virginia", "Washington", "West Virginia", "Wisconsin", "Wyoming",
}


def _bad_request(message):
    raise HTTPException(status_code=400, detail=message)


def _distinct_values(conn, column):
    rows = conn.execute(
        f"SELECT DISTINCT {column} FROM {TABLE} WHERE {COL_GEO_LEVEL} = ?",
        (STATE_LEVEL,),
    ).fetchall()
    return {row[0] for row in rows if row[0] is not None}


def _metric_value(num, den, is_ratio):
    """A state's metric for one year; None when CMS suppressed the data."""
    if num is None:
        return None
    if not is_ratio:
        return float(num)
    if not den:  # missing or zero denominator
        return None
    return num / den

def rank_states(records, n):

    ranked = []
    for rec in records:
        if rec["state"] not in US_STATES:
            continue
        start, end = rec["start_value"], rec["end_value"]
        if start is None or end is None or start <= 0:
            continue
        ranked.append({
            "state": rec["state"],
            "start_value": round(start, 2),
            "end_value": round(end, 2),
            "pct_change": round((end - start) / start * 100, 2),
        })
    ranked.sort(key=lambda r: (-r["pct_change"], r["state"]))
    return ranked[:n]


def _query_records(conn, drug, start_year, end_year, metric):
    num, den = METRICS[metric]
    is_ratio = den is not None
    den_sql = (
        f"SUM(CASE WHEN {COL_YEAR} = ? THEN {den} END) AS start_den, "
        f"SUM(CASE WHEN {COL_YEAR} = ? THEN {den} END) AS end_den"
        if is_ratio else "NULL AS start_den, NULL AS end_den"
    )
    sql = f"""
        SELECT {COL_STATE} AS state,
               SUM(CASE WHEN {COL_YEAR} = ? THEN {num} END) AS start_num,
               SUM(CASE WHEN {COL_YEAR} = ? THEN {num} END) AS end_num,
               {den_sql}
        FROM {TABLE}
        WHERE {COL_GEO_LEVEL} = ?
          AND LOWER({COL_DRUG}) = ?
          AND {COL_YEAR} IN (?, ?)
        GROUP BY {COL_STATE}
    """
    params = [start_year, end_year]
    if is_ratio:
        params += [start_year, end_year]
    params += [STATE_LEVEL, drug.lower(), start_year, end_year]

    return [
        {
            "state": row["state"],
            "start_value": _metric_value(row["start_num"], row["start_den"], is_ratio),
            "end_value": _metric_value(row["end_num"], row["end_den"], is_ratio),
        }
        for row in conn.execute(sql, params).fetchall()
    ]


@router.get("/rankings")
@cached("rankings")
def get_rankings(
    drug: str = Query(..., description="Brand name, e.g. Ozempic (any case)"),
    start_year: int = Query(..., description="Earlier year to compare from"),
    end_year: int = Query(..., description="Later year to compare to"),
    metric: str = Query("claims", description="One of: " + ", ".join(METRICS)),
    n: int = Query(10, description=f"How many states to return (1 to {MAX_N})"),
):
    """Top-N states by percent change in `metric` from start_year to end_year."""
    drug = drug.strip()
    if metric not in METRICS:
        _bad_request(f"Unknown metric '{metric}'. Choose one of: {', '.join(METRICS)}.")
    if not 1 <= n <= MAX_N:
        _bad_request(f"n must be between 1 and {MAX_N}.")
    if start_year >= end_year:
        _bad_request("start_year must be earlier than end_year.")

    try:
        conn = get_connection()
    except (FileNotFoundError, RuntimeError) as exc:  # database file is missing
        raise HTTPException(status_code=503, detail=str(exc))
    conn.row_factory = sqlite3.Row

    with closing(conn):
        known_drugs = {d.lower() for d in _distinct_values(conn, COL_DRUG)}
        if drug.lower() not in known_drugs:
            _bad_request(f"Unknown drug '{drug}'.")
        known_years = _distinct_values(conn, COL_YEAR)
        missing = [y for y in (start_year, end_year) if y not in known_years]
        if missing:
            available = ", ".join(str(y) for y in sorted(known_years))
            _bad_request(f"No data for year(s) {missing}. Available years: {available}.")
        records = _query_records(conn, drug, start_year, end_year, metric)

    ranked = rank_states(records, n)
    if not ranked:
        raise HTTPException(
            status_code=404,
            detail=f"No states have {drug} data for both {start_year} and {end_year}.",
        )
    return ranked