"""Shared API-call helper for every Streamlit view (member B).

Usage in any view:
    from api_client import api_get
    data = api_get("/states", {"drug": "Ozempic", "year": 2023, "metric": "claims_per_bene"})
    if data is None:
        return   # error already shown to the user
"""
import os

import requests
import streamlit as st

API_URL = os.getenv("API_URL", "http://127.0.0.1:8000")


def api_get(endpoint: str, params: dict | None = None):
    """GET from FastAPI. Returns parsed JSON, or None after showing an error."""
    try:
        resp = requests.get(f"{API_URL}{endpoint}", params=params, timeout=10)
    except requests.exceptions.ConnectionError:
        st.error(f"Can't reach the API at {API_URL}. Is uvicorn running?")
        return None
    except requests.exceptions.Timeout:
        st.error("The API took too long to respond. Try again.")
        return None

    if resp.status_code == 200:
        return resp.json()

    try:
        detail = resp.json().get("detail", resp.text)
    except ValueError:
        detail = resp.text

    if resp.status_code == 400:
        st.warning(f"Invalid input: {detail}")
    elif resp.status_code == 404:
        st.info(f"No data: {detail}")
    else:
        st.error(f"API error {resp.status_code}: {detail}")
    return None
