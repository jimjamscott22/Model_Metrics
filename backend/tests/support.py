"""Shared test helpers: an httpx client that serves recorded fixtures, never the network."""

from __future__ import annotations

from pathlib import Path

import httpx

FIXTURES = Path(__file__).resolve().parent / "fixtures"


def route(request: httpx.Request) -> str:
    host = request.url.host
    if host == "models.dev" and request.url.path == "/api.json":
        return "catalogue"
    if host == "datasets-server.huggingface.co":
        if request.url.params.get("config") == "text_style_control":
            assert request.url.params["where"] == "\"category\"='math'"
            return "arena-math"
        return "arena_vision" if request.url.params.get("config") == "vision" else "arena"
    if host == "raw.githubusercontent.com":
        return "swebench"
    raise AssertionError(f"unexpected request in test: {request.url}")


def make_client(overrides: dict[str, httpx.Response | Exception] | None = None) -> httpx.AsyncClient:
    """Serve fixtures by source key; an override replaces that source's response or raises."""
    overrides = overrides or {}

    def handler(request: httpx.Request) -> httpx.Response:
        key = route(request)
        if key in overrides:
            override = overrides[key]
            if isinstance(override, Exception):
                raise override
            return override
        return httpx.Response(200, content=(FIXTURES / f"{key}.json").read_bytes())

    return httpx.AsyncClient(transport=httpx.MockTransport(handler))
