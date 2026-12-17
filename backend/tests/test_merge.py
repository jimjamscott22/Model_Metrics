import re
from datetime import date

from app.labs import LabConfig
from app.merge import build_model, pick_score
from app.sources.catalogue import CatalogueEntry
from app.sources.scores import ScoreEntry

LAB = LabConfig(name="X Lab", vendor="x", open=True, flagship=re.compile("^X"), exclude=(), hue=None)


def entry(name: str = "X", input_price: float | None = 3.0, output_price: float | None = 15.0) -> CatalogueEntry:
    return CatalogueEntry(name=name, lab="x", released_at=date(2026, 11, 5), context=200_000,
                          input_price=input_price, output_price=output_price)


def test_pick_score_prefers_default_over_higher_variant():
    assert pick_score("X", [ScoreEntry("X", 80.0), ScoreEntry("X thinking", 90.0)]) == (80.0, "X")


def test_pick_score_falls_back_to_closest_variant():
    assert pick_score("X", [ScoreEntry("X thinking", 90.0), ScoreEntry("X (high)", 85.0)]) == (85.0, "X (high)")


def test_pick_score_rejects_siblings():
    assert pick_score("X", [ScoreEntry("X mini", 70.0)]) is None


def test_pick_score_prefer_standard():
    entries = [ScoreEntry("X", 90.0, standard_harness=False), ScoreEntry("X", 70.0, standard_harness=True)]
    assert pick_score("X", entries, prefer_standard=True) == (70.0, "X")
    # Without a standard-harness result, the best submission for the model counts.
    entries = [ScoreEntry("X", 60.0), ScoreEntry("X", 75.0)]
    assert pick_score("X", entries, prefer_standard=True) == (75.0, "X")


def test_build_model_cost_blend():
    model = build_model(LAB, 120, entry(), False, {})
    assert model.cost == 6.0
    assert build_model(LAB, 120, entry(output_price=None), False, {}).cost is None


def test_build_model_fields():
    model = build_model(LAB, 120, entry("Claude Opus 5.5"), True, {})
    assert model.id == "claude-opus-5-5"
    assert model.released == "Nov 2026"
    assert model.released_at == date(2026, 11, 5)
    assert model.preview is True
    assert model.lab == "X Lab" and model.hue == 120 and model.open is True
    assert model.context == 200_000


def test_build_model_records_variant():
    scores = {
        "coding": [ScoreEntry("X thinking", 88.0)],
        "overall": [ScoreEntry("x-lab/x", 1500.0)],
    }
    model = build_model(LAB, 120, entry(), False, scores)
    assert model.coding == 88.0
    assert model.overall == 1500.0
    assert model.variants == {"coding": "X thinking"}


def test_build_model_missing_field_is_none():
    model = build_model(LAB, 120, entry(), False, {"overall": [ScoreEntry("Other", 1.0)]})
    assert model.overall is None
    assert model.coding is None
    assert model.longctx is None
    assert model.speed is None
