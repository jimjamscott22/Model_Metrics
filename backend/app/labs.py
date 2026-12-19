"""Tracked-labs config (labs.toml) and automatic hue assignment."""

from __future__ import annotations

import re
import sys
from dataclasses import dataclass
from pathlib import Path

if sys.version_info >= (3, 11):
    import tomllib
else:  # pragma: no cover - exercised only on Python 3.10
    import tomli as tomllib

DEFAULT_LABS_PATH = Path(__file__).resolve().parent / "labs.toml"


@dataclass(frozen=True)
class LabConfig:
    name: str
    vendor: str
    open: bool
    flagship: re.Pattern[str]
    exclude: tuple[re.Pattern[str], ...]
    hue: int | None
    allow_deprecated: bool = False
    families: tuple[re.Pattern[str], ...] = ()


def load_labs(path: Path = DEFAULT_LABS_PATH) -> list[LabConfig]:
    with path.open("rb") as f:
        raw = tomllib.load(f)
    return [
        LabConfig(
            name=entry["name"],
            vendor=entry["vendor"],
            open=bool(entry.get("open", False)),
            flagship=re.compile(entry["flagship"]),
            exclude=tuple(re.compile(p) for p in entry.get("exclude", [])),
            hue=entry.get("hue"),
            allow_deprecated=entry.get("allow_deprecated", False),
            families=tuple(re.compile(p) for p in entry.get("families", [])),
        )
        for entry in raw.get("lab", [])
    ]


def assign_hues(labs: list[LabConfig]) -> dict[str, int]:
    """Keep configured hues; give each other lab the centre of the widest free gap.

    Unconfigured labs are placed in alphabetical order so the result is stable for a
    given config. Gaps wrap around 360; equal gaps resolve to the lower hue.
    """
    hues = {lab.name: lab.hue for lab in labs if lab.hue is not None}
    taken = sorted(set(hues.values()))
    for lab in sorted((l for l in labs if l.hue is None), key=lambda l: l.name):
        if not taken:
            new = 0
        else:
            best: tuple[float, int] | None = None  # (-width, hue) so min() picks widest, then lowest
            for i, start in enumerate(taken):
                end = taken[i + 1] if i + 1 < len(taken) else taken[0] + 360
                width = end - start
                centre = round(start + width / 2) % 360
                candidate = (-width, centre)
                if best is None or candidate < best:
                    best = candidate
            new = best[1]
        hues[lab.name] = new
        taken = sorted(set(taken) | {new})
    return hues
