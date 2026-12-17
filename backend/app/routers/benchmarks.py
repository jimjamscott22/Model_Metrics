"""Benchmarks router: serves the data the dashboard fetches from BENCHMARK_API_URL."""

from fastapi import APIRouter, Request, Response

from app.refresh import current_state, iso_utc
from app.schemas import BenchmarkModel

router = APIRouter()


@router.get("/latest", response_model=list[BenchmarkModel])
async def get_latest_benchmarks(request: Request, response: Response) -> list[BenchmarkModel]:
    """Return the current benchmark scores for all tracked models.

    The body stays a plain JSON array (docs/API-Integration-Guide.md), so older
    dashboards keep working. When the data comes from a successful refresh, the
    X-Data-Refreshed-At header carries its time (ISO 8601, UTC); it is absent
    while the bundled snapshot is being served.
    """
    state = current_state(request.app)
    if state.refreshed_at is not None:
        response.headers["X-Data-Refreshed-At"] = iso_utc(state.refreshed_at)
    return state.models
