"""Cost Comparison tab (member C: Shloka): cost per claim / per beneficiary and share of GLP-1 spending by drug.

Calls GET /options for the dropdowns and GET /costs for the numbers, through the shared api_get helper.
"""
import pandas as pd
import plotly.express as px
import streamlit as st

from api_client import api_get

NATIONAL = "All states (national)"
MEASURES = {"Cost per claim ($)": "cost_per_claim", "Cost per beneficiary ($)": "cost_per_bene"}


def render():
    st.header("Cost comparison")
    st.write("What each GLP-1 drug costs Medicare Part D per prescription and per patient, "
             "and each drug's share of total GLP-1 spending.")

    options = api_get("/options")
    if options is None:
        return

    left, right = st.columns(2)
    year = left.selectbox("Year", sorted(options["years"], reverse=True), key="costs_year")
    state = right.selectbox("State", [NATIONAL, *options["states"]], key="costs_state")

    params = {"year": year} if state == NATIONAL else {"year": year, "state": state}
    rows = api_get("/costs", params)
    if rows is None:
        return
    df = pd.DataFrame(rows)

    measure = st.radio("Cost measure", list(MEASURES), horizontal=True, key="costs_measure")
    column = MEASURES[measure]
    shown = df.dropna(subset=[column]).sort_values(column)
    st.subheader(f"{measure}, {year}, {state}")
    st.plotly_chart(px.bar(shown, x=column, y="drug", orientation="h", labels={column: measure, "drug": ""}),
                    width="stretch")

    st.subheader("Share of GLP-1 spending (%)")
    st.plotly_chart(px.pie(df, names="drug", values="share_pct", hole=0.4), width="stretch")

    table = df.set_index("drug").rename(columns={"cost_per_claim": "Cost per claim ($)",
                                                 "cost_per_bene": "Cost per beneficiary ($)",
                                                 "share_pct": "Share of spending (%)"})
    st.dataframe(table, width="stretch")
    if df["cost_per_bene"].isna().any():
        st.caption("Blank cost per beneficiary: CMS hides beneficiary counts under 11 for privacy.")
    st.caption("Source: CMS Medicare Part D Prescribers by Geography and Drug. Medicare mostly covers people "
               "65+, and generally excludes weight-loss-only drugs, so Wegovy and Zepbound look small.")
