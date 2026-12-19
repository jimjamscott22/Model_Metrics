"""Daily refresh: select flagships, merge scores, keep the last good result on disk.

Rules (see the design spec, section 3):
- If the catalogue fails, nothing changes.
- A family with no catalogue match keeps its previous *fetched* row, or is omitted.
- A failed score source leaves that field at its previous fetched value for the same
  model id, else None. Snapshot values are never mixed into fetched rows.
- Each successful refresh is written atomically to latest.json.
"""

from __future__ import annotations

import asyncio
import dataclasses
import logging
import os
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Literal

import httpx
from pydantic import BaseModel, Field, ValidationError

from app.data import SNAPSHOT_MODELS
from app.labs import LabConfig, assign_hues
from app.merge import build_model
from app.schemas import BenchmarkModel
from app.selection import select_flagship
from app.sources.catalogue import CatalogueEntry, fetch_catalogue
from app.sources.scores import SCORE_SOURCES, ScoreEntry

log = logging.getLogger(__name__)

DEFAULT_DATA_PATH = Path(__file__).resolve().parent.parent / "data" / "latest.json"
SCHEMA_VERSION = 2


@dataclass
class SourceStatus:
    ok: bool
    at: datetime
    error: str | None = None


@dataclass
class RefreshState:
    models: list[BenchmarkModel]
    refreshed_at: datetime | None
    sources: dict[str, SourceStatus] = field(default_factory=dict)
    from_snapshot: bool = False


class _PersistedSource(BaseModel):
    ok: bool
    at: datetime
    error: str | None = None


class _Persisted(BaseModel):
    version: Literal[1, 2]
    refreshed_at: datetime
    models: list[BenchmarkModel] = Field(min_length=1)
    sources: dict[str, _PersistedSource]


def snapshot_state() -> RefreshState:
    return RefreshState(models=list(SNAPSHOT_MODELS), refreshed_at=None, sources={}, from_snapshot=True)


def current_state(app: Any) -> RefreshState:
    """The app's served state; the snapshot if the lifespan has not set one."""
    return getattr(app.state, "refresh", None) or snapshot_state()


def iso_utc(moment: datetime) -> str:
    return moment.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def load_state(path: Path) -> RefreshState:
    try:
        persisted = _Persisted.model_validate_json(path.read_bytes())
    except FileNotFoundError:
        log.warning("No saved data at %s; serving the bundled snapshot until the first refresh", path)
        return snapshot_state()
    except (OSError, ValidationError, ValueError) as exc:
        log.warning("Ignoring unreadable or outdated %s (%s); serving the bundled snapshot", path, exc.__class__.__name__)
        return snapshot_state()
    models = persisted.models
    sources = {k: SourceStatus(**v.model_dump()) for k, v in persisted.sources.items()}
    if persisted.version == 1:
        # The old reasoning index uses a different scale from Arena Math.
        sources.pop("reasoning", None)
        models = [
            model.model_copy(update={
                "reasoning": None,
                "variants": {key: value for key, value in model.variants.items() if key != "reasoning"},
            })
            for model in models
        ]
    return RefreshState(
        models=models,
        refreshed_at=persisted.refreshed_at,
        sources=sources,
        from_snapshot=False,
    )


def _save(state: RefreshState, path: Path) -> None:
    assert state.refreshed_at is not None
    payload = _Persisted(
        version=SCHEMA_VERSION,
        refreshed_at=state.refreshed_at,
        models=state.models,
        sources={k: _PersistedSource(**dataclasses.asdict(v)) for k, v in state.sources.items()},
    )
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(payload.model_dump_json(indent=1))
    os.replace(tmp, path)  # atomic on POSIX and Windows: readers never see a half-written file


def _error_text(exc: BaseException) -> str:
    return f"{exc.__class__.__name__}: {exc}"[:300]


async def refresh(state: RefreshState, client: httpx.AsyncClient, labs: list[LabConfig], path: Path) -> RefreshState:
    now = datetime.now(timezone.utc)
    sources = dict(state.sources)

    try:
        catalogue = await fetch_catalogue(client)
    except Exception as exc:  # any failure, including a parser bug, keeps the current data
        log.warning("Catalogue fetch failed; keeping current data: %s", _error_text(exc))
        sources["catalogue"] = SourceStatus(ok=False, at=now, error=_error_text(exc))
        return dataclasses.replace(state, sources=sources)
    sources["catalogue"] = SourceStatus(ok=True, at=now)

    fields = list(SCORE_SOURCES)
    results = await asyncio.gather(*(SCORE_SOURCES[f](client) for f in fields), return_exceptions=True)
    scores: dict[str, list[ScoreEntry]] = {}
    failed: set[str] = set()
    for name, result in zip(fields, results):
        if isinstance(result, Exception):
            log.warning("Score source %r failed; keeping its previous values: %s", name, _error_text(result))
            sources[name] = SourceStatus(ok=False, at=now, error=_error_text(result))
            failed.add(name)
        elif isinstance(result, BaseException):
            raise result  # cancellation and the like must propagate
        else:
            scores[name] = result
            sources[name] = SourceStatus(ok=True, at=now)

    previous = [] if state.from_snapshot else state.models
    hues = assign_hues(labs)
    models: list[BenchmarkModel] = []
    for provider in labs:
        # Older caches contain only the primary row. Keep it even if the
        # flagship pattern changes, without borrowing a sibling's scores.
        cached = {}
        for row in previous:
            if row.lab == provider.name:
                family = next((p for p in provider.families if p.search(row.name)), provider.flagship)
                cached[family] = row
        for pattern in (provider.flagship, *provider.families):
            lab = dataclasses.replace(provider, flagship=pattern)
            old = cached.get(pattern)
            model = _refresh_family(lab, hues[lab.name], catalogue, scores, failed, old)
            if model is not None:
                models.append(model)

    if not models:
        log.error("Refresh produced no rows (check labs.toml patterns); keeping current data")
        return dataclasses.replace(state, sources=sources)

    new_state = RefreshState(models=models, refreshed_at=now, sources=sources, from_snapshot=False)
    try:
        _save(new_state, path)
    except OSError as exc:
        log.error("Could not write %s: %s", path, _error_text(exc))
    return new_state


def _refresh_family(
    lab: LabConfig,
    hue: int,
    catalogue: list[CatalogueEntry],
    scores: dict[str, list[ScoreEntry]],
    failed: set[str],
    old: BenchmarkModel | None,
) -> BenchmarkModel | None:
    selected = select_flagship(lab, catalogue)
    if selected is None:
        if old is not None:
            log.warning("No catalogue model matches lab %s (pattern %r); keeping its previous row %s",
                        lab.name, lab.flagship.pattern, old.name)
            return old.model_copy(update={"hue": hue})
        else:
            log.warning("No catalogue model matches lab %s (pattern %r); family omitted", lab.name, lab.flagship.pattern)
        return None

    entry, preview = selected
    model = build_model(lab, hue, entry, preview, scores)
    update: dict[str, object] = {}
    variants = dict(model.variants)
    for name in failed:
        if old is not None and old.id == model.id:
            update[name] = getattr(old, name)
            if name in old.variants:
                variants[name] = old.variants[name]
    for name in scores:
        if getattr(model, name) is None:
            log.info("No %s score published for %s", name, model.name)
    if update:
        model = model.model_copy(update={**update, "variants": variants})
    return model
