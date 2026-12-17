"""Models.dev catalogue: release dates, context limits and base prices."""

from dataclasses import dataclass
from datetime import date
from math import isfinite

import httpx

from app.sources import SourceError, get_json

CATALOGUE_URL = "https://models.dev/api.json"


@dataclass
class CatalogueEntry:
    name: str
    lab: str  # Models.dev provider key
    released_at: date
    context: int | None
    input_price: float | None  # USD per million tokens
    output_price: float | None
    open_weights: bool | None = None
    deprecated: bool = False


def _price(value: object) -> float | None:
    if isinstance(value, (int, float)) and not isinstance(value, bool) and isfinite(value) and value >= 0:
        return float(value)
    return None


def parse_catalogue(payload: object) -> list[CatalogueEntry]:
    if not isinstance(payload, dict):
        raise SourceError("catalogue: expected Models.dev provider mapping")

    entries = []
    for provider, details in payload.items():
        models = details.get("models") if isinstance(details, dict) else None
        if not isinstance(models, dict):
            continue
        for model in models.values():
            if not isinstance(model, dict):
                continue
            name = model.get("name")
            raw_date = model.get("release_date")
            if not isinstance(name, str) or not name.strip() or not isinstance(raw_date, str):
                continue
            try:
                released_at = date.fromisoformat(raw_date)
            except ValueError:
                continue
            if released_at.isoformat() != raw_date:
                continue

            limit = model.get("limit")
            context = limit.get("context") if isinstance(limit, dict) else None
            prices = model.get("cost")
            prices = prices if isinstance(prices, dict) else {}
            open_weights = model.get("open_weights")
            entries.append(CatalogueEntry(
                name=name.strip(),
                lab=provider,
                released_at=released_at,
                context=context if type(context) is int and context > 0 else None,
                input_price=_price(prices.get("input")),
                output_price=_price(prices.get("output")),
                open_weights=open_weights if isinstance(open_weights, bool) else None,
                deprecated=model.get("status") == "deprecated",
            ))

    if not entries:
        raise SourceError("catalogue: zero usable entries")
    return entries


async def fetch_catalogue(client: httpx.AsyncClient) -> list[CatalogueEntry]:
    return parse_catalogue(await get_json(client, CATALOGUE_URL))
