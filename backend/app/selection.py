"""Pick each lab's flagship from the catalogue."""

from __future__ import annotations

import re

from app.labs import LabConfig
from app.sources.catalogue import CatalogueEntry

PREVIEW = re.compile(r"(?i)\bpreview\b")


def select_flagship(lab: LabConfig, entries: list[CatalogueEntry]) -> tuple[CatalogueEntry, bool] | None:
    """Newest matching entry; on the same day a final release beats a preview, then A-Z by name."""
    matches = [
        e for e in entries
        if e.lab == lab.vendor
        and (lab.allow_deprecated or not e.deprecated)
        and lab.flagship.search(e.name)
        and not any(p.search(e.name) for p in lab.exclude)
    ]
    if not matches:
        return None
    best = min(matches, key=lambda e: (-e.released_at.toordinal(), bool(PREVIEW.search(e.name)), e.name))
    return best, bool(PREVIEW.search(best.name))
