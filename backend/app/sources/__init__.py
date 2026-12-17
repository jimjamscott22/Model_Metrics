"""Public data sources. Each module fetches one feed into plain records."""

from __future__ import annotations

from typing import Any

import httpx


class SourceError(Exception):
    """A source failed: non-2xx, unreachable, malformed payload, or zero usable entries."""


async def get_json(client: httpx.AsyncClient, url: str, params: dict[str, Any] | None = None) -> Any:
    try:
        response = await client.get(url, params=params)
        response.raise_for_status()
        return response.json()
    except httpx.HTTPError as exc:
        raise SourceError(f"{url}: {exc}") from exc
    except ValueError as exc:  # JSON decode error
        raise SourceError(f"{url}: invalid JSON ({exc})") from exc
