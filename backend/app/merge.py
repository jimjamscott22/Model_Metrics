"""Turn a selected catalogue entry plus fetched scores into a BenchmarkModel row."""

from __future__ import annotations

import re

from app.labs import LabConfig
from app.naming import variant_rank
from app.schemas import BenchmarkModel
from app.sources.catalogue import CatalogueEntry
from app.sources.scores import ScoreEntry

SCORE_FIELDS = ("overall", "coding", "longctx", "reasoning", "vision", "speed")
_MONTHS = ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec")


def pick_score(flagship_name: str, entries: list[ScoreEntry], prefer_standard: bool = False) -> tuple[float, str] | None:
    """The default variant's score, else the closest variant's: never simply the best score.

    With prefer_standard (coding), a standard-harness result beats any other; among
    non-standard submissions for the same variant, the best one counts.
    """
    ranked = []
    for e in entries:
        rank = variant_rank(e.name, flagship_name)
        if rank is not None:
            ranked.append((rank, e))
    if not ranked:
        return None

    def key(item: tuple[int, ScoreEntry]):
        rank, e = item
        if prefer_standard:
            return (not e.standard_harness, rank, -e.value, e.name)
        return (rank, e.name)

    _, best = min(ranked, key=key)
    return best.value, best.name


def slugify(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")


def build_model(
    lab: LabConfig,
    hue: int,
    entry: CatalogueEntry,
    preview: bool,
    scores: dict[str, list[ScoreEntry]],
) -> BenchmarkModel:
    values: dict[str, float | None] = {}
    variants: dict[str, str] = {}
    for field in SCORE_FIELDS:
        picked = pick_score(entry.name, scores.get(field, []), prefer_standard=field == "coding")
        if picked is None:
            values[field] = None
            continue
        value, source_name = picked
        values[field] = round(value, 1)
        if variant_rank(source_name, entry.name) != 0:
            variants[field] = source_name

    cost = None
    if entry.input_price is not None and entry.output_price is not None:
        cost = round((3 * entry.input_price + entry.output_price) / 4, 4)

    return BenchmarkModel(
        id=slugify(entry.name),
        name=entry.name,
        lab=lab.name,
        open=lab.open if entry.open_weights is None else entry.open_weights,
        hue=hue,
        released=f"{_MONTHS[entry.released_at.month - 1]} {entry.released_at.year}",
        released_at=entry.released_at,
        preview=preview,
        context=entry.context,
        cost=cost,
        variants=variants,
        **values,
    )
