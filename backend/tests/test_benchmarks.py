from datetime import datetime, timezone

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.refresh import RefreshState, SourceStatus, snapshot_state


@pytest.fixture
def client():
    with TestClient(app) as c:  # runs the lifespan, which loads the (snapshot) state
        yield c


def test_get_latest_benchmarks_returns_expected_shape(client):
    response = client.get("/v1/benchmarks/latest")
    assert response.status_code == 200

    models = response.json()
    assert isinstance(models, list)
    assert len(models) == 10

    expected_fields = {
        "id", "name", "lab", "open", "hue", "released",
        "overall", "coding", "longctx", "reasoning", "vision", "context", "cost", "speed",
        "released_at", "preview", "variants",
    }
    assert expected_fields.issubset(models[0].keys())

    ids = [m["id"] for m in models]
    assert len(ids) == len(set(ids))


def test_latest_has_refreshed_header(client):
    snap = snapshot_state()
    client.app.state.refresh = RefreshState(
        models=snap.models, refreshed_at=datetime(2026, 12, 12, 9, tzinfo=timezone.utc), sources={}, from_snapshot=False,
    )
    response = client.get("/v1/benchmarks/latest")
    assert response.headers["X-Data-Refreshed-At"] == "2026-12-12T09:00:00Z"
    assert isinstance(response.json(), list)


def test_latest_header_exposed_to_cross_origin_pages(client):
    client.app.state.refresh = RefreshState(
        models=snapshot_state().models, refreshed_at=datetime(2026, 12, 12, 9, tzinfo=timezone.utc),
    )
    response = client.get("/v1/benchmarks/latest", headers={"Origin": "null"})
    assert "x-data-refreshed-at" in response.headers["access-control-expose-headers"].lower()


def test_latest_no_header_on_snapshot(client):
    response = client.get("/v1/benchmarks/latest")
    assert "X-Data-Refreshed-At" not in response.headers


def test_health_check(client):
    response = client.get("/health")
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "healthy"
    assert body["last_refresh"] is None
    assert body["sources"] == {}


def test_health_reports_sources(client):
    at = datetime(2026, 12, 12, 9, tzinfo=timezone.utc)
    client.app.state.refresh = RefreshState(
        models=snapshot_state().models, refreshed_at=at,
        sources={"catalogue": SourceStatus(ok=True, at=at), "overall": SourceStatus(ok=False, at=at, error="HTTP 503")},
    )
    body = client.get("/health").json()
    assert body["last_refresh"] == "2026-12-12T09:00:00Z"
    assert body["sources"]["catalogue"] == {"ok": True, "at": "2026-12-12T09:00:00Z", "error": None}
    assert body["sources"]["overall"]["ok"] is False
    assert body["sources"]["overall"]["error"] == "HTTP 503"
