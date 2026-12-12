# Auto-updating Frontier Models Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** The backend finds the newest flagship model of each tracked lab once a day, fills in the scores that public sources publish, and serves them. The dashboard shows the result, with `—` for any score no source has.

**Architecture:** A TOML config lists the tracked labs and a flagship regex for each. Small source modules each fetch one public feed into plain records. Pure functions then select each lab's flagship, match score entries to it by the variant policy, and build `BenchmarkModel` rows. An in-process asyncio loop in the FastAPI lifespan runs the refresh at startup and every 24 h. It keeps the last good result in memory and in `backend/data/latest.json`. The router serves the current rows plus an `X-Data-Refreshed-At` header.

**Tech Stack:** Python ≥3.10, FastAPI, Pydantic v2, httpx (async), `tomllib` / `tomli`, pytest. Dashboard: the existing vanilla-JS `DCLogic` component in `LLM Benchmark Dashboard.dc.html`.

**Spec:** `docs/superpowers/specs/2026-12-12-auto-update-frontier-models-design.md` (read it first; this plan argues from it)

## Global Constraints

- No API keys, no paid services, no new processes or schedulers. The refresh runs in the FastAPI process.
- Python ≥3.10. Use `tomllib` on 3.11+ and `tomli` on 3.10 (`tomli; python_version < '3.11'`).
- No value is ever guessed, interpolated, or taken from another model. Missing means `None`, which the dashboard shows as `—`.
- Snapshot values (`SNAPSHOT_MODELS`) are never mixed into fetched rows.
- When a score source lists several variants of the same model, use the **default** variant, never the best score. Smaller siblings (mini, flash, nano, lite, distilled) never count.
- Previews are eligible flagships and are flagged `preview: true`.
- Cost = `(3 * input_price + output_price) / 4`, in $ per 1M tokens. The panel label reads "blended 3:1 in:out".
- The `/v1/benchmarks/latest` response stays a plain JSON array.
- Tests never touch the live network: they use `httpx.MockTransport` with fixture files in `backend/tests/fixtures/`.
- All backend commands run from `backend/`: `uv run pytest`.

## Review Focus

1. **Two matching catalogue entries share the newest release date**, e.g. "Pro" and "Pro Preview" listed the same day. The non-preview one wins; any remaining tie is broken by name, alphabetically. Covered in Task 4.
2. **A source answers 200 but the payload is empty or malformed.** This counts as a failed source, so that source's fields keep their previous values. It is never "every score is null". Covered in Task 6.
3. **`latest.json` is corrupt or written by an older schema.** Startup logs a warning and falls back to the snapshot. It never crashes. Covered in Task 6.
4. **A tab where every model's value is null.** The chart shows a "No data yet" line instead of an empty or broken chart. Covered in Task 8.
5. **Source names carry vendor prefixes or date suffixes** (`anthropic/claude-opus-5.5`, `Claude Opus 5.5 (20261105)`). These still match the catalogue's flagship name. Covered in Task 3.

---

### Task 1: Verify sources and record fixtures

This is research. It produces fixtures and recorded decisions, not product code.

**Files:**
- Create: `backend/tests/fixtures/catalogue.json`, `arena.json`, `swebench.json` (plus one per extra source chosen)
- Modify: the spec's "Left to the builder" section. Append a "Builder decisions" list.

- [ ] **Step 1:** For each candidate source in spec §2, confirm all of these: it can be fetched without a key, the exact URL, which fields it exposes, how often it updates, and that its terms allow automated reads. The candidates are a public model catalogue such as OpenRouter's model list, Arena's published leaderboard data, and the SWE-bench Verified leaderboard. Look for sources for reasoning, vision, longctx and speed too. Where no acceptable source exists, record "none" and leave the field `None`.
- [ ] **Step 2:** Save a trimmed real response from each chosen source as a fixture. Keep about 20 entries, including the current flagship of 3 or more tracked labs, at least one preview, one mini or flash sibling, and one thinking variant.
- [ ] **Step 3:** Using real names from the catalogue fixture, write the `flagship` and `exclude` regex for each of the 10 seed labs. Record them, and each source's URL and chosen fields, under "Builder decisions" in the spec.
- [ ] **Step 4:** Commit with `git add -- backend/tests/fixtures docs/superpowers/specs && git commit -m "chore: verify data sources and record fixtures"`.

### Task 2: Lab config and hue assignment

**Files:**
- Create: `backend/app/labs.toml`, `backend/app/labs.py`
- Modify: `backend/pyproject.toml`: add `httpx` and `tomli; python_version < '3.11'` to `dependencies`, and replace the `httpx2` dev dependency with nothing, since httpx is now a runtime dependency
- Test: `backend/tests/test_labs.py`

**Interfaces:**
- Produces:
  - `@dataclass(frozen=True) class LabConfig: name: str; open: bool; flagship: re.Pattern[str]; exclude: tuple[re.Pattern[str], ...]; hue: int | None`
  - `load_labs(path: Path = DEFAULT_LABS_PATH) -> list[LabConfig]`
  - `assign_hues(labs: list[LabConfig]) -> dict[str, int]` maps each lab name to a hue

- [ ] **Step 1: Write the failing tests.**
  - `test_load_labs_seed_file`: `load_labs()` returns 10 labs. The Anthropic lab has `hue == 35` and `open is False`.
  - `test_assign_hues_keeps_configured`: configured hues come back unchanged.
  - `test_assign_hues_widest_gap`: given configured hues `[0, 90, 180]` and one unconfigured lab, the new lab gets `270`.
  - `test_assign_hues_alphabetical_and_stable`: two unconfigured labs "Zeta" and "Alpha" with configured `[0]` give `Alpha == 180`. Zeta then goes in the middle of the widest remaining gap, at `90` or `270`; when two gaps are equal, take the lower hue, so `90`. Calling it twice gives the same result.
- [ ] **Step 2:** Run `uv run pytest tests/test_labs.py -v`. Expected: FAIL (`ModuleNotFoundError: app.labs`).
- [ ] **Step 3:** Write `labs.toml` with the 10 labs, the hues from `SNAPSHOT_MODELS`, and the regexes from Task 1. Implement `labs.py`. Gaps wrap around 360°, and each new hue is rounded to an int.
- [ ] **Step 4:** Run `uv sync && uv run pytest tests/test_labs.py -v`. Expected: PASS.
- [ ] **Step 5:** Commit with the message `feat: tracked labs config with automatic hues`.

### Task 3: Name normalisation and variant matching

**Files:**
- Create: `backend/app/naming.py`
- Test: `backend/tests/test_naming.py`

**Interfaces:**
- Produces:
  - `normalise(name: str) -> str` lower-cases the name and strips any `vendor/` prefix, date suffixes (`-20261105`, `(2026-11-05)`, `-1105`) and punctuation, collapsing spaces. The variant markers in the next line are kept.
  - `variant_rank(entry_name: str, flagship_name: str) -> int | None` returns `None` for a different or sibling model, `0` for the plain default, and a positive number for a variant. A lower number is closer to the default: an effort setting ranks by level (low=1 < medium=2 < high=3), and thinking or reasoning modes rank 4 and above.
  - `SIBLING_MARKERS = ("mini", "flash", "nano", "lite", "distill", "small", "haiku")`. An entry whose normalised name contains one of these where the flagship's doesn't returns `None`.

- [ ] **Step 1: Write the failing tests.**
  - `normalise("anthropic/claude-opus-5.5") == normalise("Claude Opus 5.5 (20261105)") == "claude opus 5.5"` (Review Focus 5)
  - `variant_rank("Claude Opus 5.5", "Claude Opus 5.5") == 0`
  - `variant_rank("claude-opus-5.5-thinking", "Claude Opus 5.5") > variant_rank("Claude Opus 5.5 (high)", "Claude Opus 5.5") > 0`
  - `variant_rank("Gemini 3.5 Flash", "Gemini 3.5 Pro") is None`
  - `variant_rank("GPT-6 mini", "GPT-6") is None`
  - `variant_rank("Claude Opus 5.4", "Claude Opus 5.5") is None` (a different version is a different model)
- [ ] **Step 2:** Run `uv run pytest tests/test_naming.py -v`. Expected: FAIL.
- [ ] **Step 3:** Implement `naming.py`. Matching works on normalised names: once the variant markers are stripped from the entry, it must equal the normalised flagship name exactly.
- [ ] **Step 4:** Run the tests. Expected: PASS.
- [ ] **Step 5:** Commit with the message `feat: model name normalisation and variant ranking`.

### Task 4: Source fetchers and flagship selection

**Files:**
- Create: `backend/app/sources/__init__.py`, `backend/app/sources/catalogue.py`, `backend/app/sources/scores.py`, `backend/app/selection.py`
- Test: `backend/tests/test_sources.py`, `backend/tests/test_selection.py`

**Interfaces:**
- Consumes: `LabConfig` (Task 2), `normalise` (Task 3)
- Produces:
  - `@dataclass class CatalogueEntry: name: str; lab: str; released_at: date; context: int | None; input_price: float | None; output_price: float | None` (prices in $ per 1M)
  - `@dataclass class ScoreEntry: name: str; value: float; standard_harness: bool = False`
  - `class SourceError(Exception)`. A source raises it on a non-2xx response, a malformed payload, or zero entries.
  - `async def fetch_catalogue(client: httpx.AsyncClient) -> list[CatalogueEntry]`
  - `SCORE_SOURCES: dict[str, Callable[[httpx.AsyncClient], Awaitable[list[ScoreEntry]]]]` maps each field to its fetcher. It holds `"overall"` (Arena main text board, default view) and `"coding"` (SWE-bench Verified; `standard_harness=True` for standard-harness results), plus any field Task 1 found a source for.
  - `select_flagship(lab: LabConfig, entries: list[CatalogueEntry]) -> tuple[CatalogueEntry, bool] | None` returns the entry and its preview flag.

- [ ] **Step 1: Write the failing tests.** Serve the Task 1 fixtures with `httpx.MockTransport`. Async tests use `asyncio.run(...)`.
  - `test_fetch_catalogue_parses_fixture`: the result is non-empty, and a known flagship has the expected `released_at` and prices.
  - `test_source_empty_payload_raises`: a payload of `[]` raises `SourceError`. So does malformed JSON (Review Focus 2).
  - `test_select_newest_match`: among matching entries, the latest `released_at` wins. Entries matching `exclude` are skipped.
  - `test_select_preview_flagged`: when the newest match contains "preview", the result is `(entry, True)`.
  - `test_select_same_day_prefers_final`: when "X Pro" and "X Pro Preview" share a date, "X Pro" wins (Review Focus 1).
  - `test_select_no_match_returns_none`
- [ ] **Step 2:** Run `uv run pytest tests/test_sources.py tests/test_selection.py -v`. Expected: FAIL.
- [ ] **Step 3:** Implement the code, parsing the exact fields recorded in Task 1. A name counts as a preview when it matches `(?i)\bpreview\b`.
- [ ] **Step 4:** Run the tests. Expected: PASS.
- [ ] **Step 5:** Commit with the message `feat: source fetchers and flagship selection`.

### Task 5: Schema changes and row building

**Files:**
- Modify: `backend/app/schemas.py`, `backend/app/data.py`, `backend/tests/test_benchmarks.py`
- Create: `backend/app/merge.py`
- Test: `backend/tests/test_merge.py`

**Interfaces:**
- Consumes: `CatalogueEntry`, `ScoreEntry`, `LabConfig`, `variant_rank`
- Produces:
  - In `BenchmarkModel`, `overall`, `coding`, `longctx`, `reasoning`, `vision`, `cost` and `speed` become `float | None = None`, and `context` becomes `int | None = None`. New fields: `released_at: date | None = None`, `preview: bool = False`, and `variants: dict[str, str] = {}`.
  - `pick_score(flagship_name: str, entries: list[ScoreEntry], prefer_standard: bool = False) -> tuple[float, str] | None` returns the value and the entry name it came from.
  - `build_model(lab: LabConfig, hue: int, entry: CatalogueEntry, preview: bool, scores: dict[str, list[ScoreEntry]]) -> BenchmarkModel`. The `id` is a slug of the entry name, e.g. `"claude-opus-5-5"`, and `released` is `released_at.strftime("%b %Y")`.

- [ ] **Step 1: Write the failing tests.**
  - `test_pick_score_prefers_default_over_higher_variant`: given entries `[("X", 80.0), ("X thinking", 90.0)]`, the result is `(80.0, "X")`.
  - `test_pick_score_falls_back_to_closest_variant`: given only "X (high)" and "X thinking", the result comes from "X (high)".
  - `test_pick_score_rejects_siblings`: given only "X mini", the result is `None`.
  - `test_pick_score_prefer_standard`: for coding, a `standard_harness=True` entry beats a non-standard one, whatever their scores.
  - `test_build_model_cost_blend`: input 3.0 and output 15.0 give `cost == 6.0`.
  - `test_build_model_records_variant`: when coding came from "X thinking", `variants == {"coding": "X thinking"}`. A default match records nothing.
  - `test_build_model_missing_field_is_none`: a field with no scores gives `None`.
  - In `test_benchmarks.py`, change the expected count from 15 to 10.
- [ ] **Step 2:** Run `uv run pytest -v`. Expected: the new tests FAIL.
- [ ] **Step 3:** Implement `merge.py` and the schema changes. Cut `SNAPSHOT_MODELS` to one row per lab, keeping each lab's flagship line: for Anthropic keep Opus 4.8 and drop Sonnet 5.0, and drop o4, DeepSeek R2, Gemini 3.0 Flash and Llama 4 Maverick.
- [ ] **Step 4:** Run `uv run pytest -v`. Expected: all PASS.
- [ ] **Step 5:** Commit with the message `feat: nullable scores, variant-aware row building`.

### Task 6: Refresh state, persistence and per-source fallback

**Files:**
- Create: `backend/app/refresh.py`
- Modify: `.gitignore` (add `backend/data/`)
- Test: `backend/tests/test_refresh.py`

**Interfaces:**
- Consumes: everything from Tasks 2–5
- Produces:
  - `@dataclass class SourceStatus: ok: bool; at: datetime; error: str | None = None`
  - `@dataclass class RefreshState: models: list[BenchmarkModel]; refreshed_at: datetime | None; sources: dict[str, SourceStatus]; from_snapshot: bool`
  - `load_state(path: Path) -> RefreshState` reads `latest.json`. If the file is missing, corrupt or fails validation, it logs a WARNING and returns the snapshot state with `from_snapshot=True` and `refreshed_at=None`.
  - `async def refresh(state: RefreshState, client: httpx.AsyncClient, labs: list[LabConfig], path: Path) -> RefreshState`
  - `DEFAULT_DATA_PATH = Path(__file__).resolve().parent.parent / "data" / "latest.json"`

  `refresh` rules, in order:
  1. If the catalogue fetch fails, return `state` unchanged and record the failure in `sources`.
  2. For each lab, run `select_flagship`. On `None`, keep that lab's previous row if `state` was *not* from the snapshot, and log a WARNING naming the lab and the pattern. If there is no previous row, omit the lab and log a WARNING. Labs no longer in the config are dropped.
  3. For each score source that raises `SourceError`, that field takes the previous row's value when the model `id` is unchanged and `state` was not from the snapshot. Otherwise it is `None`.
  4. Write the new state to `path` atomically (a temp file, then `os.replace`), with `refreshed_at = now(UTC)` and `from_snapshot=False`.

- [ ] **Step 1: Write the failing tests.** Use `tmp_path` and MockTransport.
  - `test_load_state_missing_file_uses_snapshot`
  - `test_load_state_corrupt_file_uses_snapshot`: covers `"{not json"`, and also valid JSON with an unknown shape (Review Focus 3).
  - `test_refresh_happy_path_writes_file`: rows come back one per lab with `refreshed_at` set, and `load_state(path)` round-trips them.
  - `test_refresh_catalogue_failure_keeps_state`
  - `test_refresh_score_source_failure_keeps_previous_values`: a previous fetched state has coding 80.0, and Arena then returns `[]`. The previous overall value is kept and coding is fresh.
  - `test_refresh_never_fills_from_snapshot`: starting from the snapshot state with a failing coding source, every `coding` is `None`.
  - `test_refresh_lab_without_match_keeps_previous_row`
  - `test_refresh_removed_lab_dropped`
- [ ] **Step 2:** Run `uv run pytest tests/test_refresh.py -v`. Expected: FAIL.
- [ ] **Step 3:** Implement `refresh.py`. Run the score fetches concurrently with `asyncio.gather(..., return_exceptions=True)`.
- [ ] **Step 4:** Run the tests. Expected: PASS.
- [ ] **Step 5:** Commit with the message `feat: daily refresh with last-known-good persistence`.

### Task 7: Wire into the app: lifespan, header, health

**Files:**
- Modify: `backend/app/main.py`, `backend/app/routers/benchmarks.py`, `backend/tests/test_benchmarks.py`
- Create: `backend/tests/conftest.py`

**Interfaces:**
- Consumes: `load_state`, `refresh`, `load_labs`, `RefreshState`
- Produces:
  - `app.state.refresh: RefreshState`
  - The response header `X-Data-Refreshed-At`, an ISO 8601 UTC time such as `2026-12-12T09:00:00Z`. It is omitted while `refreshed_at` is `None`.
  - `/health` returns `{"status": "healthy", "last_refresh": str | None, "sources": {name: {"ok": bool, "at": str, "error": str | None}}}`
  - The environment variable `MODEL_METRICS_REFRESH=0` disables the background loop. Tests set it in `conftest.py`.

- [ ] **Step 1: Write the failing tests.**
  - `test_latest_has_refreshed_header`: set `app.state.refresh` to a state with `refreshed_at=datetime(2026,12,12,9,tzinfo=UTC)`. The header is then `2026-12-12T09:00:00Z` and the body is still a list.
  - `test_latest_no_header_on_snapshot`
  - `test_health_reports_sources`
  - Update `test_health_check` to the new shape. It must still contain `"status": "healthy"`.
- [ ] **Step 2:** Run `uv run pytest -v`. Expected: the new tests FAIL.
- [ ] **Step 3:** Implement a FastAPI `lifespan`. It runs `load_state(DEFAULT_DATA_PATH)`, then, unless disabled, starts an `asyncio` task that loops `refresh` → `asyncio.sleep(24 * 3600)`. Each iteration catches and logs every exception, so the loop never dies. The task is cancelled on shutdown. Use one shared `httpx.AsyncClient(timeout=20)`. The router reads `request.app.state.refresh`.
- [ ] **Step 4:** Run `uv run pytest -v`. Expected: all PASS. Then run the app with `uv run uvicorn app.main:app --port 8420`. `curl -i http://127.0.0.1:8420/v1/benchmarks/latest` should show the header after the first refresh, and `backend/data/latest.json` should exist.
- [ ] **Step 5:** Commit with the message `feat: run refresh in app lifespan, expose freshness`.

### Task 8: Dashboard: nulls, preview tag, variants, freshness

**Files:**
- Modify: `LLM Benchmark Dashboard.dc.html`, then mirror the same logic and template changes into `LLM Benchmark Dashboard (standalone).html`, following the README convention

**Interfaces:**
- Consumes: the API rows (nullable scores, `preview`, `variants`) and the `X-Data-Refreshed-At` header

- [ ] **Step 1:** Change `fetchModelsFromApi(url)` to return `{ models, refreshedAt }`. `refreshedAt` is the header value or `null`, and `componentDidMount` uses it. Set `lastUpdated` from `refreshedAt`, formatted as `12 Dec 09:00` in local time. When there is no header, keep the current date fallback.
- [ ] **Step 2:** In `renderVals`, define `const has = v => typeof v === 'number' && !isNaN(v)`. Filter with `has(m[metric])` before every sort: the single-metric rows (~line 325), cost (~329), speed (~333) and the `fallback` leader (~339). When the filtered list is empty, render a "No data yet" line in the chart area (Review Focus 4).
- [ ] **Step 3:** In `detail`, format `overall` and `longctx` with `has(...)`, falling back to `'—'` (today they print raw values). Under each score, show `d.variants[field]` in small muted text when it is present.
- [ ] **Step 4:** Show a small "preview" tag next to the model name, both in chart rows and in the detail header, when `m.preview` is set.
- [ ] **Step 5:** Update the `TABS` unit strings. Cost & Speed becomes `'$ blended 3:1 in:out, tokens/sec'`. Reasoning, Vision and Long-Context name the single benchmark recorded in Task 1, or stay as they are where a composite source exists.
- [ ] **Step 6: Verify by hand.** Run the backend, then open http://127.0.0.1:8420/ and check every tab. Check that rows with a null value are absent, the preview tag shows, the variant text appears under the affected scores, and the badge reads `Live · <time>`. Then stop the backend and open the standalone file: it shows the Snapshot badge and no console errors.
- [ ] **Step 7:** Commit with the message `feat(dashboard): handle missing scores, previews, variants, refresh time`.

### Task 9: Docs

**Files:**
- Modify: `README.md`, `docs/API-Integration-Guide.md`

- [ ] **Step 1:** Update the README's "Data & accuracy" section and the project structure:
  - The data now refreshes daily.
  - How to add a lab or fix a pattern in `labs.toml`.
  - `MODEL_METRICS_REFRESH=0`.
  - Where `latest.json` lives.

  Update the API guide too: nullable fields, `preview`, `variants`, the header, and the new `/health` shape.
- [ ] **Step 2:** Run `uv run pytest -v`. Expected: all PASS.
- [ ] **Step 3:** Commit with the message `docs: document auto-refresh and lab config`.
