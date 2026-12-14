"""Model name normalisation and variant matching across sources.

Sources spell the same model differently (``anthropic/claude-opus-5.5``,
``Claude Opus 5.5 (20261105)``, ``Claude Opus 5.5 (High)``). ``normalise`` reduces
names to a comparable key; ``variant_rank`` decides whether a source entry is the
flagship itself (0), a mode/effort variant of it (>0), or a different model (None).
"""

from __future__ import annotations

import re

SIBLING_MARKERS = ("mini", "flash", "nano", "lite", "distill", "small", "haiku")

EFFORT_RANKS = {"minimal": 1, "low": 1, "medium": 2, "high": 3, "xhigh": 4, "max": 5}
THINKING_MARKERS = ("thinking", "reasoning", "reasoner", "think")
THINKING_RANK = 6

_VENDOR_SLASH = re.compile(r"^[\w.-]+/")
_VENDOR_COLON = re.compile(r"^[^:/]+:\s+")
_ISO_DATE = re.compile(r"\b\d{4}-\d{2}-\d{2}\b")
_SEPARATORS = re.compile(r"[()\[\],_]")
_DATE_TOKEN = re.compile(r"^(\d{8}|\d{4})$")
_SHORT_NUMBER = re.compile(r"^\d{1,3}$")


def _split_hyphenated(token: str) -> list[str]:
    """Split on '-' and re-join version numbers written with dashes ('4-5' -> '4.5')."""
    parts = [p for p in token.split("-") if p]
    out: list[str] = []
    for part in parts:
        if out and _SHORT_NUMBER.match(part) and re.fullmatch(r"\d+(\.\d+)*", out[-1]):
            out[-1] = f"{out[-1]}.{part}"
        else:
            out.append(part)
    return out


def normalise(name: str) -> str:
    s = name.strip()
    s = _VENDOR_SLASH.sub("", s)
    s = _VENDOR_COLON.sub("", s)
    s = s.lower()
    s = _ISO_DATE.sub(" ", s)
    s = _SEPARATORS.sub(" ", s)
    tokens: list[str] = []
    for raw in s.split():
        for part in _split_hyphenated(raw):
            part = re.sub(r"[^a-z0-9.]", "", part).strip(".")
            if not part:
                continue
            if tokens and _DATE_TOKEN.match(part):
                continue  # date stamps such as 20261105 or 1105 (never the first token)
            tokens.append(part)
    return " ".join(tokens)


def variant_rank(entry_name: str, flagship_name: str) -> int | None:
    entry = normalise(entry_name).split()
    flagship = normalise(flagship_name).split()
    if not flagship or entry[: len(flagship)] != flagship:
        return None
    rest = entry[len(flagship):]
    flagship_text = " ".join(flagship)
    if any(marker in tok and marker not in flagship_text for tok in rest for marker in SIBLING_MARKERS):
        return None
    effort = 0
    thinking = False
    for tok in rest:
        if tok in EFFORT_RANKS:
            effort = max(effort, EFFORT_RANKS[tok])
        elif tok in THINKING_MARKERS:
            thinking = True
        else:
            return None  # an unknown extra word means a different model
    return effort + (THINKING_RANK if thinking else 0)
