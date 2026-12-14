import re

from app.labs import LabConfig, assign_hues, load_labs


def lab(name: str, hue: int | None = None) -> LabConfig:
    return LabConfig(name=name, vendor=name.lower(), open=False, flagship=re.compile("x"), exclude=(), hue=hue)


def test_load_labs_seed_file():
    labs = load_labs()
    assert len(labs) == 10
    anthropic = next(l for l in labs if l.name == "Anthropic")
    assert anthropic.hue == 35
    assert anthropic.open is False
    assert anthropic.vendor == "anthropic"
    assert anthropic.flagship.search("Claude Fable 5.2")


def test_assign_hues_keeps_configured():
    labs = [lab("A", 10), lab("B", 200)]
    assert assign_hues(labs) == {"A": 10, "B": 200}


def test_assign_hues_widest_gap():
    labs = [lab("A", 0), lab("B", 90), lab("C", 180), lab("New")]
    assert assign_hues(labs)["New"] == 270


def test_assign_hues_alphabetical_and_stable():
    labs = [lab("Base", 0), lab("Zeta"), lab("Alpha")]
    first = assign_hues(labs)
    assert first["Alpha"] == 180
    assert first["Zeta"] == 90  # two equal gaps (0-180, 180-360): lower hue wins
    assert assign_hues(labs) == first


def test_assign_hues_none_configured():
    hues = assign_hues([lab("B"), lab("A")])
    assert hues == {"A": 0, "B": 180}
