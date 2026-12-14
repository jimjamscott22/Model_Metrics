"""Score sources. Each fetcher returns every entry it publishes; matching happens later."""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from typing import Any

import httpx

from app.sources import SourceError, get_json
from app.sources.catalogue import CATALOGUE_URL, catalogue_models, display_name

ARENA_URL = "https://datasets-server.huggingface.co/filter"
ARENA_DATASET = "lmarena-ai/leaderboard-dataset"
ARENA_PAGE = 100
ARENA_MAX_PAGES = 20
SWEBENCH_URL = "https://raw.githubusercontent.com/SWE-bench/swe-bench.github.io/master/data/leaderboards.json"


@dataclass
class ScoreEntry:
    name: str
    value: float
    standard_harness: bool = False


def _number(value: Any) -> float | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    return float(value)


async def _fetch_arena(client: httpx.AsyncClient, config: str) -> list[ScoreEntry]:
    """LMArena leaderboard (HF dataset, 'latest' split), the 'overall' category of one board."""
    entries: list[ScoreEntry] = []
    offset = 0
    for _ in range(ARENA_MAX_PAGES):
        payload = await get_json(client, ARENA_URL, params={
            "dataset": ARENA_DATASET, "config": config, "split": "latest",
            "where": "\"category\"='overall'", "offset": offset, "length": ARENA_PAGE,
        })
        if not isinstance(payload, dict) or not isinstance(payload.get("rows"), list):
            raise SourceError(f"arena/{config}: payload has no 'rows' list")
        rows = payload["rows"]
        for r in rows:
            row = r.get("row") if isinstance(r, dict) else None
            if not isinstance(row, dict):
                continue
            rating = _number(row.get("rating"))
            if isinstance(row.get("model_name"), str) and rating is not None:
                entries.append(ScoreEntry(row["model_name"], rating))
        offset += len(rows)
        total = payload.get("num_rows_total")
        if not rows or not isinstance(total, int) or offset >= total:
            break
    if not entries:
        raise SourceError(f"arena/{config}: zero usable entries")
    return entries


async def fetch_arena_overall(client: httpx.AsyncClient) -> list[ScoreEntry]:
    return await _fetch_arena(client, "text")


async def fetch_arena_vision(client: httpx.AsyncClient) -> list[ScoreEntry]:
    return await _fetch_arena(client, "vision")


async def fetch_swebench_verified(client: httpx.AsyncClient) -> list[ScoreEntry]:
    """SWE-bench Verified. 'Mini: …' tags mark the standard mini-swe-agent harness."""
    payload = await get_json(client, SWEBENCH_URL)
    boards = payload.get("leaderboards") if isinstance(payload, dict) else None
    if not isinstance(boards, list):
        raise SourceError("swebench: payload has no 'leaderboards' list")
    verified = next((b for b in boards if isinstance(b, dict) and b.get("name") == "Verified"), None)
    entries: list[ScoreEntry] = []
    for r in (verified or {}).get("results") or []:
        if not isinstance(r, dict):
            continue
        value = _number(r.get("resolved"))
        tags = [t for t in r.get("tags") or [] if isinstance(t, str)]
        model = next((t.split(":", 1)[1].strip() for t in tags if t.startswith("Model:")), None) or r.get("model_display")
        if value is None or not isinstance(model, str) or not model:
            continue
        effort = r.get("reasoning_effort")
        name = f"{model} ({effort})" if isinstance(effort, str) and effort else model
        entries.append(ScoreEntry(name, value, standard_harness=any(t.startswith("Mini:") for t in tags)))
    if not entries:
        raise SourceError("swebench: zero usable Verified entries")
    return entries


async def fetch_intelligence_index(client: httpx.AsyncClient) -> list[ScoreEntry]:
    """Artificial Analysis Intelligence Index, as embedded in OpenRouter's model list."""
    entries = []
    for m in catalogue_models(await get_json(client, CATALOGUE_URL)):
        aa = (m.get("benchmarks") or {}).get("artificial_analysis") if isinstance(m.get("benchmarks"), dict) else None
        value = _number(aa.get("intelligence_index")) if isinstance(aa, dict) else None
        name = display_name(m)
        if value is not None and name:
            entries.append(ScoreEntry(name, value))
    if not entries:
        raise SourceError("intelligence index: zero usable entries")
    return entries


ScoreFetcher = Callable[[httpx.AsyncClient], Awaitable[list[ScoreEntry]]]

SCORE_SOURCES: dict[str, ScoreFetcher] = {
    "overall": fetch_arena_overall,
    "coding": fetch_swebench_verified,
    "reasoning": fetch_intelligence_index,
    "vision": fetch_arena_vision,
}
