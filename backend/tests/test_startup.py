"""First run: startup waits for the first refresh instead of serving the bundled snapshot."""

import asyncio
from datetime import datetime, timezone

import pytest
from fastapi.testclient import TestClient

import app.main as main
from app.main import app
from app.refresh import RefreshState


@pytest.fixture
def refresh_on(monkeypatch):
    monkeypatch.setenv("MODEL_METRICS_REFRESH", "1")
    monkeypatch.setattr(main, "load_labs", lambda: [])


def _fresh(state, *_args):
    return RefreshState(models=state.models, refreshed_at=datetime(2026, 12, 16, tzinfo=timezone.utc))


def test_first_run_serves_refreshed_data_to_first_request(refresh_on, monkeypatch):
    async def slow_refresh(state, *args):
        await asyncio.sleep(0.2)  # long enough that a non-waiting startup would serve the snapshot
        return _fresh(state)

    monkeypatch.setattr(main, "refresh", slow_refresh)
    with TestClient(app) as client:
        response = client.get("/v1/benchmarks/latest")
    assert response.headers["X-Data-Refreshed-At"] == "2026-12-16T00:00:00Z"


def test_first_run_starts_anyway_if_refresh_is_slow(refresh_on, monkeypatch):
    async def stuck_refresh(state, *args):
        await asyncio.sleep(30)
        return _fresh(state)

    monkeypatch.setattr(main, "refresh", stuck_refresh)
    monkeypatch.setattr(main, "FIRST_REFRESH_TIMEOUT_SECONDS", 0.1)
    with TestClient(app) as client:
        response = client.get("/v1/benchmarks/latest")
    assert response.status_code == 200
    assert "X-Data-Refreshed-At" not in response.headers


def test_first_run_starts_if_refresh_fails(refresh_on, monkeypatch):
    async def failing_refresh(state, *args):
        raise RuntimeError("all sources down")

    monkeypatch.setattr(main, "refresh", failing_refresh)
    with TestClient(app) as client:
        assert client.get("/v1/benchmarks/latest").status_code == 200
