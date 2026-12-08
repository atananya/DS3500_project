"""Streamlit page: Trends over time. Owner: Coco. Called from B's app/streamlit_app.py as trends.render()."""
import pandas as pd
import plotly.express as px
import requests
import streamlit as st

API_URL = "http://localhost:8000"
METRIC_LABELS = {"claims": "Total claims", "spending": "Total drug cost ($)", "beneficiaries": "Beneficiaries"}


def call_api(path: str, params: dict = None):
    """Swap this for B's shared API helper once it's merged."""
    try:
        resp = requests.get(API_URL + path, params=params, timeout=15)
    except requests.exceptions.RequestException:
        st.error(f"Can't reach the API at {API_URL}. Is uvicorn running?")
        return None

    if resp.status_code != 200:
        try:
            detail = resp.json()["detail"]
        except Exception:
            detail = resp.text
        st.error(f"API error {resp.status_code}: {detail}")
        return None
    return resp.json()


def render() -> None:
    st.header("Trends over time")
    st.write("National Medicare Part D totals by year, with the change from the year before.")

    options = call_api("/options")
    if options is None:
        return

    defaults = [d for d in ["Ozempic", "Trulicity", "Mounjaro"] if d in options["drugs"]]
    drugs = st.multiselect("Drugs", options["drugs"], default=defaults)
    metric = st.selectbox("Metric", options["metrics"], format_func=lambda m: METRIC_LABELS[m])

    if not drugs:
        st.info("Pick at least one drug.")
        return

    data = call_api("/trends", {"drugs": drugs, "metric": metric})
    if data is None:
        return

    df = pd.DataFrame(data)
    fig = px.line(df, x="year", y="value", color="drug", markers=True,
                  labels={"value": METRIC_LABELS[metric], "year": "Year", "drug": "Drug"})
    st.plotly_chart(fig, use_container_width=True)

    st.subheader("Year-over-year % change")
    table = df.rename(columns={"drug": "Drug", "year": "Year", "value": METRIC_LABELS[metric],
                               "pct_change": "% change"})
    st.dataframe(table, hide_index=True, use_container_width=True)

    st.caption("Medicare Part D only (mostly people 65+). Drugs used only for weight loss are mostly not covered, "
               "so Wegovy and Zepbound look small. A blank % change means it's the first year or CMS hid the value.")
