"""FastAPI app. Shared file: each member adds their router here on its own line, which keeps merges easy."""
import logging

from fastapi import FastAPI

from api import cache
from api.routes import options, rankings, states, trends
# from api.routes import costs   # uncomment when C's cost comparison is merged

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")

app = FastAPI(title="GLP-1 Medicare Explorer API")
app.include_router(options.router)
app.include_router(trends.router)
app.include_router(states.router)
# app.include_router(costs.router)
app.include_router(rankings.router)
app.include_router(cache.router)