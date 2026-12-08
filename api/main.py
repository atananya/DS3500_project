"""FastAPI app. Shared file: each member adds their router here on its own line, which keeps merges easy."""
import logging

from fastapi import FastAPI

from api.routes import options, trends
# from api.routes import states, costs, rankings   # uncomment as teammates merge

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")

app = FastAPI(title="GLP-1 Medicare Explorer API")
app.include_router(options.router)
app.include_router(trends.router)
# app.include_router(states.router)
# app.include_router(costs.router)
# app.include_router(rankings.router)

from api.routes import states
app.include_router(states.router)

from api.routes import costs
app.include_router(costs.router)


# Missing or wrongly typed parameters (e.g. year=abc) return 400 like every other invalid input,
# instead of FastAPI's default 422. (Shloka: shared validation)
from fastapi import Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse


@app.exception_handler(RequestValidationError)
async def bad_input(request: Request, exc: RequestValidationError):
    problems = "; ".join(f"{'.'.join(str(p) for p in e['loc'][1:])}: {e['msg']}" for e in exc.errors())
    return JSONResponse(status_code=400, content={"detail": f"Invalid input: {problems}"})
