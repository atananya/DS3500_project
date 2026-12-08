"""State Map tab (member B): choropleth with drug, year and metric dropdowns."""
import pandas as pd
import plotly.express as px
import requests
import streamlit as st

from api_client import API_URL, api_get

METRIC_LABELS = {
    "claims_per_bene": "Claims per beneficiary",
    "cost_per_bene": "Cost per beneficiary ($)",
    "cost_per_claim": "Cost per claim ($)",
    "total_cost": "Total drug cost ($)",
}

# Used only if A's /options endpoint isn't available yet
FALLBACK_DRUGS = ["Ozempic", "Trulicity", "Mounjaro", "Victoza", "Rybelsus", "Wegovy"]
FALLBACK_YEARS = [2019, 2020, 2021, 2022, 2023]

STATE_ABBR = {
    "Alabama": "AL", "Alaska": "AK", "Arizona": "AZ", "Arkansas": "AR", "California": "CA",
    "Colorado": "CO", "Connecticut": "CT", "Delaware": "DE", "District of Columbia": "DC",
    "Florida": "FL", "Georgia": "GA", "Hawaii": "HI", "Idaho": "ID", "Illinois": "IL",
    "Indiana": "IN", "Iowa": "IA", "Kansas": "KS", "Kentucky": "KY", "Louisiana": "LA",
    "Maine": "ME", "Maryland": "MD", "Massachusetts": "MA", "Michigan": "MI", "Minnesota": "MN",
    "Mississippi": "MS", "Missouri": "MO", "Montana": "MT", "Nebraska": "NE", "Nevada": "NV",
    "New Hampshire": "NH", "New Jersey": "NJ", "New Mexico": "NM", "New York": "NY",
    "North Carolina": "NC", "North Dakota": "ND", "Ohio": "OH", "Oklahoma": "OK", "Oregon": "OR",
    "Pennsylvania": "PA", "Rhode Island": "RI", "South Carolina": "SC", "South Dakota": "SD",
    "Tennessee": "TN", "Texas": "TX", "Utah": "UT", "Vermont": "VT", "Virginia": "VA",
    "Washington": "WA", "West Virginia": "WV", "Wisconsin": "WI", "Wyoming": "WY",
}


def _options():
    """Drug/year lists from /options; quietly fall back if it's not there."""
    try:
        r = requests.get(f"{API_URL}/options", timeout=5)
        if r.ok:
            o = r.json()
            return o.get("drugs") or FALLBACK_DRUGS, o.get("years") or FALLBACK_YEARS
    except Exception:
        pass
    return FALLBACK_DRUGS, FALLBACK_YEARS


def render():
    st.subheader("GLP-1 use by state")
    st.caption("Per-beneficiary and per-claim values so large states don't dominate.")

    drugs, years = _options()
    c1, c2, c3 = st.columns(3)
    drug_index = drugs.index("Ozempic") if "Ozempic" in drugs else 0
    drug = c1.selectbox("Drug", drugs, index=drug_index, key="states_drug")
    year = c2.selectbox("Year", sorted(years, reverse=True), key="states_year")
    metric = c3.selectbox("Metric", list(METRIC_LABELS), format_func=METRIC_LABELS.get, key="states_metric")

    data = api_get("/states", {"drug": drug, "year": year, "metric": metric})
    if not data:
        return

    df = pd.DataFrame(data)
    df["abbr"] = df["state"].map(lambda s: s if s in STATE_ABBR.values() else STATE_ABBR.get(s))
    dropped = df[df["abbr"].isna()]["state"].tolist()
    df = df.dropna(subset=["abbr"])

    label = METRIC_LABELS[metric]
    fig = px.choropleth(
        df, locations="abbr", locationmode="USA-states", scope="usa",
        color="value", hover_name="state", color_continuous_scale="Blues",
        labels={"value": label},
    )
    fig.update_layout(margin=dict(l=0, r=0, t=10, b=0), height=500)
    st.plotly_chart(fig, use_container_width=True)

    m1, m2, m3 = st.columns(3)
    top, low = df.loc[df["value"].idxmax()], df.loc[df["value"].idxmin()]
    m1.metric(f"Highest: {top['state']}", f"{top['value']:,.2f}")
    m2.metric(f"Lowest: {low['state']}", f"{low['value']:,.2f}")
    m3.metric("States with data", f"{len(df)} / 51")

    with st.expander("Data table"):
        st.dataframe(
            df[["state", "value"]].rename(columns={"value": label}).sort_values(label, ascending=False),
            hide_index=True, use_container_width=True,
        )

    if len(df) < 51:
        st.caption("Missing states have suppressed counts (CMS hides small numbers for privacy).")
    if dropped:
        st.caption(f"Not shown on map: {', '.join(dropped)}")
