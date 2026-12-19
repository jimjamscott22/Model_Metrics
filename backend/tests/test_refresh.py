import asyncio
import dataclasses
import json
import logging
import re

import httpx
import pytest

from app.data import SNAPSHOT_MODELS
from app.labs import load_labs
from app.refresh import RefreshState, load_state, refresh, snapshot_state
from tests.support import FIXTURES, make_client


def do_refresh(state: RefreshState, path, overrides=None, labs=None) -> RefreshState:
    async def go():
        async with make_client(overrides) as client:
            return await refresh(state, client, labs or load_labs(), path)

    return asyncio.run(go())


def by_name(state: RefreshState) -> dict:
    return {m.name: m for m in state.models}


@pytest.fixture
def fetched(tmp_path) -> RefreshState:
    """A state as produced by a successful refresh from the fixtures."""
    return do_refresh(snapshot_state(), tmp_path / "seed.json")


def test_load_state_missing_file_uses_snapshot(tmp_path, caplog):
    with caplog.at_level(logging.WARNING):
        state = load_state(tmp_path / "latest.json")
    assert state.from_snapshot is True
    assert state.refreshed_at is None
    assert [m.id for m in state.models] == [m.id for m in SNAPSHOT_MODELS]
    assert "latest.json" in caplog.text


@pytest.mark.parametrize(
    "content",
    ["{not json", '{"foo": 1}', '[{"id": "gpt55"}]', '{"version": 1, "refreshed_at": "x", "models": [], "sources": {}}'],
)
def test_load_state_corrupt_file_uses_snapshot(tmp_path, caplog, content):  # Review Focus 3
    path = tmp_path / "latest.json"
    path.write_text(content)
    with caplog.at_level(logging.WARNING):
        state = load_state(path)
    assert state.from_snapshot is True
    assert state.refreshed_at is None
    assert caplog.records and caplog.records[-1].levelno == logging.WARNING


def test_refresh_happy_path_writes_file(tmp_path):
    path = tmp_path / "data" / "latest.json"
    state = do_refresh(snapshot_state(), path)
    assert state.from_snapshot is False
    assert state.refreshed_at is not None and state.refreshed_at.tzinfo is not None
    assert len(state.models) == 13
    assert len({m.lab for m in state.models}) == 10
    assert all(s.ok for s in state.sources.values())

    fable = by_name(state)["Claude Fable 5.2"]
    assert fable.id == "claude-fable-5-2"
    assert fable.overall == pytest.approx(1477, abs=1)
    assert fable.variants["overall"] == "Claude Fable 5.2 (Max)"
    assert fable.reasoning == pytest.approx(1508.9)
    assert "Gemini 4 Argon" in by_name(state)
    assert by_name(state)["GPT-6.2 Sol"].cost == 4
    assert {"GPT-6.3 Astra", "Claude Sonnet 5.5", "Claude Opus 5.5"} <= by_name(state).keys()
    assert "Claude Sonnet 5" not in by_name(state)
    assert by_name(state)["Muse Wonder"].open is False
    assert fable.coding is None  # SWE-bench has no entry for it
    assert fable.cost == 16.0

    loaded = load_state(path)
    assert loaded.from_snapshot is False
    assert loaded.models == state.models
    assert loaded.refreshed_at == state.refreshed_at
    assert loaded.sources == state.sources
    assert not list(path.parent.glob("*.tmp"))


def test_load_state_removes_legacy_reasoning_only(tmp_path):
    path = tmp_path / "latest.json"
    do_refresh(snapshot_state(), path)
    persisted = json.loads(path.read_text())
    persisted["version"] = 1
    legacy = next(model for model in persisted["models"] if model["name"] == "Claude Fable 5.2")
    legacy["reasoning"] = 65
    expected_variants = {key: value for key, value in legacy["variants"].items() if key != "reasoning"}
    legacy["variants"]["reasoning"] = "Old variant"
    path.write_text(json.dumps(persisted))

    loaded = load_state(path)
    fable = by_name(loaded)["Claude Fable 5.2"]
    assert fable.reasoning is None
    assert fable.variants == expected_variants
    assert fable.overall == legacy["overall"]
    assert "reasoning" not in loaded.sources
    assert loaded.sources["overall"].ok


def test_refresh_catalogue_failure_keeps_state(tmp_path, fetched):
    path = tmp_path / "latest.json"
    state = do_refresh(fetched, path, {"catalogue": httpx.Response(503)})
    assert state.models == fetched.models
    assert state.refreshed_at == fetched.refreshed_at
    assert state.sources["catalogue"].ok is False
    assert not path.exists()


def test_refresh_score_source_failure_keeps_previous_values(tmp_path, fetched):  # Review Focus 2
    rows = [m.model_copy(update={"overall": 1234.0, "coding": 80.0}) if m.lab == "Anthropic" else m for m in fetched.models]
    previous = dataclasses.replace(fetched, models=rows)
    state = do_refresh(previous, tmp_path / "latest.json", {"arena": httpx.Response(200, json={"rows": []})})
    fable = by_name(state)["Claude Fable 5.2"]
    assert fable.overall == 1234.0  # Arena failed: previous value kept
    assert fable.variants.get("overall") == "Claude Fable 5.2 (Max)"
    assert fable.coding is None  # SWE-bench succeeded: fresh value (none published)
    assert state.sources["overall"].ok is False
    assert state.sources["coding"].ok is True


def test_refresh_never_fills_from_snapshot(tmp_path):
    state = do_refresh(snapshot_state(), tmp_path / "latest.json", {"arena": httpx.Response(500)})
    assert state.from_snapshot is False
    assert all(m.overall is None for m in state.models)
    assert all(m.coding is None for m in state.models)


def test_refresh_lab_without_match_keeps_previous_row(tmp_path, fetched, caplog):
    labs = [dataclasses.replace(l, flagship=re.compile("^Nothing$")) if l.name == "Anthropic" else l for l in load_labs()]
    with caplog.at_level(logging.WARNING):
        state = do_refresh(fetched, tmp_path / "latest.json", labs=labs)
    assert by_name(state)["Claude Fable 5.2"] == by_name(fetched)["Claude Fable 5.2"]
    assert "Anthropic" in caplog.text and "^Nothing$" in caplog.text


def test_refresh_lab_without_match_and_no_previous_is_omitted(tmp_path, caplog):
    labs = [dataclasses.replace(l, flagship=re.compile("^Nothing$")) if l.name == "Anthropic" else l for l in load_labs()]
    with caplog.at_level(logging.WARNING):
        state = do_refresh(snapshot_state(), tmp_path / "latest.json", labs=labs)
    assert "Claude Fable 5.2" not in by_name(state)
    assert len(state.models) == 12
    assert "Anthropic" in caplog.text


def test_refresh_removed_lab_dropped(tmp_path, fetched):
    labs = [l for l in load_labs() if l.name != "Meta"]
    state = do_refresh(fetched, tmp_path / "latest.json", labs=labs)
    assert "Meta" not in {m.lab for m in state.models}
    assert len(state.models) == 12


def test_refresh_no_rows_at_all_keeps_state(tmp_path, fetched):
    labs = [dataclasses.replace(l, flagship=re.compile("^Nothing$"), families=()) for l in load_labs()]
    state = do_refresh(dataclasses.replace(fetched, models=[]), tmp_path / "latest.json", labs=labs)
    assert state.models == []
    assert not (tmp_path / "latest.json").exists()


def test_snapshot_state_shape():
    state = snapshot_state()
    assert state.from_snapshot and state.refreshed_at is None and state.sources == {}


def test_family_refresh_isolated_after_restart(tmp_path, fetched):
    catalogue = json.loads((FIXTURES / "catalogue.json").read_bytes())
    models = catalogue["anthropic"]["models"]
    for key in list(models):
        if models[key]["name"].startswith("Claude Sonnet"):
            del models[key]
    models["new-opus"] = {"name": "Claude Opus 6", "release_date": "2027-01-01"}
    state = do_refresh(load_state(tmp_path / "seed.json"), tmp_path / "latest.json", {
        "catalogue": httpx.Response(200, json=catalogue),
        "arena": httpx.Response(503),
    })
    rows = by_name(state)
    assert len(rows) == len(state.models) == 13
    assert rows["Claude Sonnet 5.5"] == by_name(fetched)["Claude Sonnet 5.5"]
    assert rows["Claude Fable 5.2"] == by_name(fetched)["Claude Fable 5.2"]
    assert "Claude Opus 5.5" not in rows
    assert rows["Claude Opus 6"].overall is None
