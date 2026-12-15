import re
from datetime import date

from app.labs import LabConfig, load_labs
from app.selection import select_flagship
from app.sources.catalogue import CatalogueEntry


def lab(flagship: str, exclude: tuple[str, ...] = ()) -> LabConfig:
    return LabConfig(
        name="X Lab", vendor="x", open=False, flagship=re.compile(flagship),
        exclude=tuple(re.compile(p) for p in exclude), hue=None,
    )


def entry(name: str, day: date, vendor: str = "x") -> CatalogueEntry:
    return CatalogueEntry(name=name, lab=vendor, released_at=day, context=None, input_price=None, output_price=None)


def test_select_newest_match():
    entries = [
        entry("X Pro 1", date(2026, 1, 1)),
        entry("X Pro 2", date(2026, 6, 1)),
        entry("X Pro 3 Experimental", date(2026, 9, 1)),
        entry("X Mini", date(2026, 12, 1)),
    ]
    picked, preview = select_flagship(lab(r"^X Pro", exclude=(r"(?i)experimental",)), entries)
    assert picked.name == "X Pro 2"
    assert preview is False


def test_select_only_from_lab_vendor():
    entries = [entry("X Pro 1", date(2026, 1, 1)), entry("X Pro 9", date(2026, 12, 1), vendor="reseller")]
    picked, _ = select_flagship(lab(r"^X Pro"), entries)
    assert picked.name == "X Pro 1"


def test_select_preview_flagged():
    entries = [entry("X Pro 1", date(2026, 1, 1)), entry("X Pro 2 Preview", date(2026, 6, 1))]
    picked, preview = select_flagship(lab(r"^X Pro"), entries)
    assert picked.name == "X Pro 2 Preview"
    assert preview is True


def test_select_same_day_prefers_final():  # Review Focus 1
    day = date(2026, 6, 1)
    for order in ([0, 1], [1, 0]):
        names = ["X Pro Preview", "X Pro"]
        entries = [entry(names[i], day) for i in order]
        picked, preview = select_flagship(lab(r"^X Pro"), entries)
        assert picked.name == "X Pro"
        assert preview is False


def test_select_same_day_remaining_tie_alphabetical():
    day = date(2026, 6, 1)
    entries = [entry("X Pro B", day), entry("X Pro A", day)]
    picked, _ = select_flagship(lab(r"^X Pro"), entries)
    assert picked.name == "X Pro A"


def test_select_no_match_returns_none():
    assert select_flagship(lab(r"^Nope"), [entry("X Pro", date(2026, 1, 1))]) is None


def test_deprecated_flagship_requires_lab_opt_in():
    from dataclasses import replace

    candidate = replace(entry("X Pro", date(2026, 12, 12)), deprecated=True)
    config = lab(r"^X Pro$")
    assert select_flagship(config, [candidate]) is None
    assert select_flagship(replace(config, allow_deprecated=True), [candidate]) == (candidate, False)


def test_seed_patterns_against_catalogue_fixture():
    import asyncio

    from app.sources.catalogue import fetch_catalogue
    from tests.support import make_client

    async def go():
        async with make_client() as client:
            return await fetch_catalogue(client)

    entries = asyncio.run(go())
    picked = {l.name: select_flagship(l, entries) for l in load_labs()}
    names = {k: v[0].name for k, v in picked.items() if v}
    assert names == {
        "Anthropic": "Claude Fable 5.2",
        "OpenAI": "GPT-6.3 Astra",
        "Google": "Gemini 4 Argon",
        "xAI": "Grok 4.7",
        "Meta": "Muse Wonder",
        "DeepSeek": "DeepSeek V4 Pro",
        "Alibaba": "Qwen4 Max",
        "Zhipu": "GLM-5.4",
        "MiniMax": "MiniMax-M4",
        "Mistral AI": "Mistral Large 4",
    }
