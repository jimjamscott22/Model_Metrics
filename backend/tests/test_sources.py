import asyncio
from datetime import date

import httpx
import pytest

from app.sources import SourceError
from app.sources.catalogue import fetch_catalogue
from app.sources.scores import SCORE_SOURCES
from tests.support import make_client


def run(coro_fn, client):
    async def go():
        async with client:
            return await coro_fn(client)

    return asyncio.run(go())


def test_fetch_catalogue_parses_fixture():
    entries = run(fetch_catalogue, make_client())
    assert entries
    fable = next(e for e in entries if e.name == "Claude Fable 5.2")
    assert fable.lab == "anthropic"
    assert fable.released_at == date(2026, 11, 9)
    assert fable.input_price == pytest.approx(8.0)
    assert fable.output_price == pytest.approx(40.0)
    assert fable.context == 1_000_000


def test_fetch_catalogue_reads_primary_provider():
    entries = run(fetch_catalogue, make_client())
    assert sum(e.lab == "anthropic" and e.name == "Claude Fable 5.2" for e in entries) == 1
    meta = next(e for e in entries if e.lab == "meta" and e.name == "Muse Wonder")
    assert meta.open_weights is False


@pytest.mark.parametrize(
    "response",
    [
        httpx.Response(200, json={"anthropic": {"models": {}}}),
        httpx.Response(200, json=[]),
        httpx.Response(200, content=b"{not json"),
        httpx.Response(503, text="down"),
    ],
)
def test_catalogue_bad_payload_raises(response):  # Review Focus 2
    with pytest.raises(SourceError):
        run(fetch_catalogue, make_client({"catalogue": response}))


def test_catalogue_requires_an_exact_release_day():
    model = {"name": "X", "release_date": "2026-12"}
    response = httpx.Response(200, json={"provider": {"models": {
        "month": model,
        "compact": {**model, "release_date": "20261201"},
    }}})
    with pytest.raises(SourceError):
        run(fetch_catalogue, make_client({"catalogue": response}))


def test_catalogue_network_error_raises():
    with pytest.raises(SourceError):
        run(fetch_catalogue, make_client({"catalogue": httpx.ConnectError("boom")}))


@pytest.mark.parametrize(("field", "key"), [("overall", "arena"), ("vision", "arena_vision"), ("coding", "swebench"), ("reasoning", "arena-math")])
def test_score_source_empty_payload_raises(field, key):  # Review Focus 2
    empty = {"arena": {"rows": []}, "arena_vision": {"rows": []}, "swebench": {"leaderboards": []}, "arena-math": {"rows": []}}[key]
    with pytest.raises(SourceError):
        run(SCORE_SOURCES[field], make_client({key: httpx.Response(200, json=empty)}))
    with pytest.raises(SourceError):
        run(SCORE_SOURCES[field], make_client({key: httpx.Response(200, content=b"<html>")}))


def test_arena_overall_parses_fixture():
    entries = run(SCORE_SOURCES["overall"], make_client())
    by_name = {e.name: e.value for e in entries}
    assert by_name["Claude Fable 5.2 (Max)"] == pytest.approx(1477, abs=1)
    assert len(entries) == 19


def test_swebench_marks_standard_harness():
    entries = run(SCORE_SOURCES["coding"], make_client())
    by_name = {e.name: e for e in entries}
    # Model tag plus the effort setting, so variant ranking can see it.
    assert by_name["claude-4-5-opus (high)"].standard_harness is True
    assert by_name["claude-opus-4-5"].standard_harness is False


def test_reasoning_reads_arena_math():
    entries = run(SCORE_SOURCES["reasoning"], make_client())
    by_name = {e.name: e.value for e in entries}
    assert by_name["Claude Fable 5.2 (Max)"] == pytest.approx(1508.9, abs=0.1)
