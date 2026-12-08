"""Shared input checks for every endpoint (member C: Shloka).

Each check returns the value as it is stored in the database, or raises HTTP 400 with a clear message.
Allowed years, states and drugs are read from the prescriptions table, so the checks stay correct
when the data pipeline loads more years or drugs.

Usage in a route:
    year = validate_year(conn, year)
    state = validate_state(conn, "ma")       # -> "Massachusetts"
    drug = validate_drug(conn, "ozempic")    # -> "Ozempic"
    metric = validate_metric("Claims", ["claims", "spending"])   # -> "claims"
"""
from fastapi import HTTPException

TABLE = "prescriptions"

# Two-letter codes, so ?state=MA works as well as ?state=Massachusetts.
STATE_CODES = {
    "AL": "Alabama", "AK": "Alaska", "AZ": "Arizona", "AR": "Arkansas", "CA": "California",
    "CO": "Colorado", "CT": "Connecticut", "DE": "Delaware", "DC": "District of Columbia",
    "FL": "Florida", "GA": "Georgia", "HI": "Hawaii", "ID": "Idaho", "IL": "Illinois",
    "IN": "Indiana", "IA": "Iowa", "KS": "Kansas", "KY": "Kentucky", "LA": "Louisiana",
    "ME": "Maine", "MD": "Maryland", "MA": "Massachusetts", "MI": "Michigan", "MN": "Minnesota",
    "MS": "Mississippi", "MO": "Missouri", "MT": "Montana", "NE": "Nebraska", "NV": "Nevada",
    "NH": "New Hampshire", "NJ": "New Jersey", "NM": "New Mexico", "NY": "New York",
    "NC": "North Carolina", "ND": "North Dakota", "OH": "Ohio", "OK": "Oklahoma", "OR": "Oregon",
    "PA": "Pennsylvania", "RI": "Rhode Island", "SC": "South Carolina", "SD": "South Dakota",
    "TN": "Tennessee", "TX": "Texas", "UT": "Utah", "VT": "Vermont", "VA": "Virginia",
    "WA": "Washington", "WV": "West Virginia", "WI": "Wisconsin", "WY": "Wyoming",
    "PR": "Puerto Rico", "GU": "Guam", "VI": "Virgin Islands",
}


def _distinct(conn, column, where=""):
    return [row[0] for row in conn.execute(f"SELECT DISTINCT {column} FROM {TABLE} {where} ORDER BY 1")]


def _bad(name, value, hint=""):
    raise HTTPException(status_code=400, detail=f"Invalid {name}: {value}{hint}")


def validate_year(conn, year):
    years = _distinct(conn, "year")
    if year not in years:
        _bad("year", year, f". Available: {years[0]}-{years[-1]}" if years else "")
    return year


def validate_state(conn, state):
    """Full name or two-letter code, any case: "ma", " MA " and "massachusetts" all give "Massachusetts"."""
    text = str(state).strip()
    name = STATE_CODES.get(text.upper(), text)
    for stored in _distinct(conn, "state", "WHERE geo_level = 'State'"):
        if stored.lower() == name.lower():
            return stored
    _bad("state", state)


def validate_drug(conn, drug):
    """Brand name, any case: "ozempic" gives "Ozempic"."""
    text = str(drug).strip().lower()
    for stored in _distinct(conn, "drug"):
        if stored.lower() == text:
            return stored
    _bad("drug", drug)


def validate_metric(metric, allowed):
    cleaned = str(metric).strip().lower()
    if cleaned not in allowed:
        _bad("metric", metric, f". Choose one of: {', '.join(allowed)}")
    return cleaned
