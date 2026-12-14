"""FastAPI app serving benchmark data and the dashboard for the LLM Benchmark Dashboard."""

import asyncio
import contextlib
import logging
import os
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any

import httpx
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse

from app.labs import load_labs
from app.refresh import DEFAULT_DATA_PATH, current_state, iso_utc, load_state, refresh
from app.routers import benchmarks

log = logging.getLogger(__name__)

REPO_ROOT = Path(__file__).resolve().parent.parent.parent
DASHBOARD_PATH = REPO_ROOT / "LLM Benchmark Dashboard (standalone).html"
REFRESH_INTERVAL_SECONDS = 24 * 3600


async def _refresh_forever(app: FastAPI, client: httpx.AsyncClient, path: Path) -> None:
    while True:
        try:
            labs = load_labs()  # re-read each time, so labs.toml edits apply at the next refresh
            app.state.refresh = await refresh(current_state(app), client, labs, path)
        except Exception:  # the loop must never die; the next attempt is in 24 h
            log.exception("Refresh failed")
        await asyncio.sleep(REFRESH_INTERVAL_SECONDS)


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    path = Path(os.environ.get("MODEL_METRICS_DATA_PATH") or DEFAULT_DATA_PATH)
    app.state.refresh = load_state(path)
    if os.environ.get("MODEL_METRICS_REFRESH", "1") == "0":
        yield
        return
    async with httpx.AsyncClient(timeout=20, follow_redirects=True) as client:
        task = asyncio.create_task(_refresh_forever(app, client, path))
        try:
            yield
        finally:
            task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await task


app = FastAPI(
    title="Model Metrics Benchmarks API",
    description="Serves live benchmark scores for the LLM Benchmark Dashboard.",
    version="1.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["GET"],
    allow_headers=["*"],
    expose_headers=["X-Data-Refreshed-At"],  # let cross-origin dashboards read the freshness header
)

app.include_router(benchmarks.router, prefix="/v1/benchmarks", tags=["Benchmarks"])


@app.get("/health", tags=["Health"])
async def health_check(request: Request) -> dict[str, Any]:
    """Health check, plus when data was last refreshed and how each source fared."""
    state = current_state(request.app)
    return {
        "status": "healthy",
        "last_refresh": iso_utc(state.refreshed_at) if state.refreshed_at else None,
        "sources": {
            name: {"ok": s.ok, "at": iso_utc(s.at), "error": s.error} for name, s in state.sources.items()
        },
    }


@app.get("/", include_in_schema=False)
async def dashboard() -> FileResponse:
    """Serve the dashboard so the whole app runs from one origin."""
    return FileResponse(DASHBOARD_PATH)
