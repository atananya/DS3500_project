"""FastAPI app. Shared file: each member adds their router here on its own line, which keeps merges easy."""
import logging

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from api import cache
from api.routes import costs, options, rankings, states, trends

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")

app = FastAPI(title="GLP-1 Medicare Explorer API")
app.include_router(options.router)
app.include_router(trends.router)
app.include_router(states.router)
app.include_router(costs.router)
app.include_router(rankings.router)
app.include_router(cache.router)  


@app.exception_handler(RequestValidationError)
async def bad_input(request: Request, exc: RequestValidationError):
    problems = "; ".join(f"{'.'.join(str(p) for p in e['loc'][1:])}: {e['msg']}" for e in exc.errors())
    return JSONResponse(status_code=400, content={"detail": f"Invalid input: {problems}"})