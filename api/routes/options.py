"""GET /options - values for every team member's dropdowns. Owner: Coco."""
import logging

import pandas as pd
from fastapi import APIRouter, HTTPException

from api.cache import cached
from api.db import get_connection
from api.routes.trends import METRICS

logger = logging.getLogger(__name__)
router = APIRouter()


@router.get("/options")
@cached("options")
def get_options():
    logger.info("GET /options")
    conn = get_connection()
    try:
        drugs = pd.read_sql_query("SELECT DISTINCT drug FROM prescriptions ORDER BY drug", conn)["drug"].tolist()
        years = pd.read_sql_query("SELECT DISTINCT year FROM prescriptions ORDER BY year", conn)["year"].tolist()
        states = pd.read_sql_query(
            "SELECT DISTINCT state FROM prescriptions WHERE geo_level = 'State' ORDER BY state", conn
        )["state"].tolist()
    finally:
        conn.close()

    if not drugs:
        logger.error("/options: the prescriptions table is empty")
        raise HTTPException(status_code=404, detail="The database is empty. Run: python data/load_data.py")
    return {"drugs": drugs, "years": years, "states": states, "metrics": list(METRICS)}
