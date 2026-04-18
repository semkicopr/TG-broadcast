"""FastAPI entrypoint for TG-broadcast web panel."""

from __future__ import annotations

import logging
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.exceptions import HTTPException
from fastapi.responses import RedirectResponse
from starlette.middleware.sessions import SessionMiddleware
from starlette.staticfiles import StaticFiles

from app.config import settings
from app.core.monitor import start_scheduler, stop_scheduler
from app.db.session import init_db
from app.web.routes import router as web_router

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s: %(message)s",
)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    await init_db()
    start_scheduler()
    try:
        yield
    finally:
        stop_scheduler()


app = FastAPI(title="TG-broadcast", lifespan=lifespan)
app.add_middleware(SessionMiddleware, secret_key=settings.secret_key, max_age=60 * 60 * 24 * 7)


@app.exception_handler(HTTPException)
async def http_exception_handler(request, exc: HTTPException):  # noqa: ARG001
    # Translate auth-failure redirects (307 with Location header) into a real redirect.
    loc = exc.headers.get("Location") if exc.headers else None
    if exc.status_code in (307, 308) and loc:
        return RedirectResponse(loc, status_code=exc.status_code)
    from fastapi.responses import JSONResponse

    return JSONResponse({"detail": exc.detail}, status_code=exc.status_code)


static_dir = Path(__file__).parent / "web" / "static"
static_dir.mkdir(parents=True, exist_ok=True)
app.mount("/static", StaticFiles(directory=str(static_dir)), name="static")

app.include_router(web_router)


@app.get("/healthz")
async def healthz():
    return {"status": "ok"}
