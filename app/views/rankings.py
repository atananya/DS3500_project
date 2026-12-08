import os

import pandas as pd
import plotly.express as px
import requests
import streamlit as st

API_URL = os.getenv("API_URL", "http://localhost:8000")

METRIC_LABELS = {
    "claims": "Total claims",
    "spending": "Total drug cost ($)",
    "beneficiaries": "Beneficiaries",
    "claims_per_bene": "Claims per beneficiary",
    "cost_per_claim": "Cost per claim ($)",
}
FALLBACK_DRUGS = ["Ozempic", "Mounjaro", "Trulicity", "Wegovy", "Rybelsus", "Victoza"]
FALLBACK_YEARS = list(range(2019, 2025))


def api_get(path, params=None, quiet=False):
    """GET from the API; shows a readable error and returns None on failure."""
    try:
        resp = requests.get(f"{API_URL}{path}", params=params, timeout=15)
    except requests.RequestException:
        if not quiet:
            st.error(f"Can't reach the API at {API_URL}. Is the FastAPI server running?")
        return None
    if resp.status_code != 200:
        if not quiet:
            try:
                detail = resp.json().get("detail", resp.text)
            except ValueError:
                detail = resp.text
            show = st.warning if resp.status_code == 404 else st.error
            show(detail)
        return None
    return resp.json()


def render():
    st.header("Growth rankings")
    st.caption(
        "Which states grew fastest between two years? States missing data for "
        "either year (CMS hides small counts) are left out."
    )

    options = api_get("/options", quiet=True) or {}
    drugs = options.get("drugs") or FALLBACK_DRUGS
    years = sorted(options.get("years") or FALLBACK_YEARS)

    col1, col2 = st.columns(2)
    drug_index = drugs.index("Ozempic") if "Ozempic" in drugs else 0
    drug = col1.selectbox("Drug", drugs, index=drug_index, key="rank_drug")
    metric = col2.selectbox(
        "Metric", list(METRIC_LABELS), format_func=METRIC_LABELS.get, key="rank_metric"
    )

    col3, col4, col5 = st.columns(3)
    start_choices = years[:-1]
    start_index = start_choices.index(2021) if 2021 in start_choices else 0
    start_year = col3.selectbox("From year", start_choices, index=start_index, key="rank_start")
    end_choices = [y for y in years if y > start_year]
    end_year = col4.selectbox(
        "To year", end_choices, index=len(end_choices) - 1, key="rank_end"
    )
    n = col5.slider("Number of states", min_value=3, max_value=25, value=10, key="rank_n")

    data = api_get("/rankings", params={
        "drug": drug, "start_year": start_year, "end_year": end_year,
        "metric": metric, "n": n,
    })
    if not data:
        return

    df = pd.DataFrame(data)
    label = METRIC_LABELS[metric]

    fig = px.bar(
        df, x="pct_change", y="state", orientation="h",
        labels={"pct_change": f"% change in {label.lower()}", "state": ""},
        title=f"Top {len(df)} states by growth in {drug} {label.lower()}, "
              f"{start_year} to {end_year}",
    )
    fig.update_yaxes(categoryorder="total ascending")  # biggest growth on top
    fig.update_layout(height=max(300, 28 * len(df) + 120))
    st.plotly_chart(fig, use_container_width=True)

    st.subheader("Comparison table")
    st.caption("Click a column header to sort.")
    table = df.rename(columns={
        "state": "State",
        "start_value": f"{label} ({start_year})",
        "end_value": f"{label} ({end_year})",
        "pct_change": "% change",
    })
    st.dataframe(table, use_container_width=True, hide_index=True)