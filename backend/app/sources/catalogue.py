"""OpenRouter's public model list: names, listing dates, context windows and prices."""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date, datetime, timezone
from typing import Any

import httpx

from app.sources import SourceError, get_json

CATALOGUE_URL = "https://openrouter.ai/api/v1/models"

_VENDOR_PREFIX = re.compile(r"^[^:]+:\s+")


@dataclass
class CatalogueEntry:
    name: str
    lab: str  # vendor slug from the model id, e.g. "anthropic"
    released_at: date
    context: int | None
    input_price: float | None  # $ per 1M tokens
    output_price: float | None  # $ per 1M tokens


def catalogue_models(payload: Any) -> list[dict[str, Any]]:
    """The base (non-serving-variant) model dicts of a catalogue payload."""
    if not isinstance(payload, dict) or not isinstance(payload.get("data"), list):
        raise SourceError("catalogue: payload has no 'data' list")
    return [
        m for m in payload["data"]
        if isinstance(m, dict) and isinstance(m.get("id"), str) and "/" in m["id"] and ":" not in m["id"]
    ]


def display_name(model: dict[str, Any]) -> str:
    return _VENDOR_PREFIX.sub("", str(model.get("name", ""))).strip()


def _per_million(value: Any) -> float | None:
    try:
        price = float(value)
    except (TypeError, ValueError):
        return None
    return round(price * 1_000_000, 6) if price >= 0 else None


def parse_catalogue(payload: Any) -> list[CatalogueEntry]:
    entries = []
    for m in catalogue_models(payload):
        name = display_name(m)
        created = m.get("created")
        if not name or not isinstance(created, (int, float)):
            continue
        pricing = m.get("pricing") or {}
        context = m.get("context_length")
        entries.append(
            CatalogueEntry(
                name=name,
                lab=m["id"].split("/", 1)[0],
                released_at=datetime.fromtimestamp(created, timezone.utc).date(),
                context=context if isinstance(context, int) and context > 0 else None,
                input_price=_per_million(pricing.get("prompt")),
                output_price=_per_million(pricing.get("completion")),
            )
        )
    if not entries:
        raise SourceError("catalogue: zero usable entries")
    return entries


async def fetch_catalogue(client: httpx.AsyncClient) -> list[CatalogueEntry]:
    return parse_catalogue(await get_json(client, CATALOGUE_URL))
