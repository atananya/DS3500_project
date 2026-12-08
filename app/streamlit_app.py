"""Streamlit shell: one tab per feature (member B).
Run from repo root:  streamlit run app/streamlit_app.py
"""
import importlib

import streamlit as st

st.set_page_config(page_title="GLP-1 Medicare Explorer", layout="wide")
st.title("GLP-1 Medicare Explorer")
st.caption("Medicare Part D spending and use of GLP-1 drugs by year, state and drug (CMS data)")

# (tab label, module in app/views/)
TABS = [
    ("Trends", "trends"),
    ("State Map", "states"),
    ("Cost Comparison", "costs"),
    ("Growth Rankings", "rankings"),
]

for tab, (label, module_name) in zip(st.tabs([t[0] for t in TABS]), TABS):
    with tab:
        try:
            view = importlib.import_module(f"views.{module_name}")
        except ModuleNotFoundError:
            st.info(f"{label} is still being built.")
            continue
        view.render()
