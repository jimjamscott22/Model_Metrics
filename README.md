# LLM Benchmark Dashboard

A clean, single-file dashboard that ranks frontier and open-weight language models across the benchmarks that actually matter — overall Arena Elo, coding (SWE-bench Verified), long-context & agentic performance, and cost vs. speed.

Built as a self-contained HTML file: no build step, no dependencies to install, no framework to configure. Open it in a browser and it runs. Point it at an API and it goes live.

![Dashboard: horizontal bar leaderboard with per-lab colors, tab switcher, and a hover detail panel](img/Model-Metrics.png)

---

## Features

- **Four benchmark views** — Overall (Arena Elo), Coding (SWE-bench Verified %), Long-Context & Agentic (0–100 composite), and a combined Cost & Speed panel.
- **Bold per-lab colors** — every model gets a distinct hue that stays consistent across every view and the legend.
- **Hover for detail** — mousing over any row surfaces that model's full stat line in the side panel (release date, all metrics, cost, speed).
- **Sorted automatically** — each view ranks models by that metric; cost sorts cheapest-first, speed sorts fastest-first.
- **Live or offline** — ships with a curated snapshot as a built-in fallback; set one URL to switch to live daily data.
- **Zero dependencies** — a single HTML file. Works from `file://`, any static host, or a wall display.

---

## Quick start

**Run the full app (live data):**

```bash
cd backend
uv sync
uv run uvicorn app.main:app --reload --port 8420
```

Then open **<http://127.0.0.1:8420/>** — the backend serves the dashboard itself, wired to its own `/v1/benchmarks/latest` endpoint. One process, one URL, no manual editing.

**Just want to look at it offline (snapshot data)?** Open `LLM Benchmark Dashboard (standalone).html` directly in a browser instead — no backend needed.

**Want to edit it?** Edit `LLM Benchmark Dashboard.dc.html` — it holds the template and logic in a readable form. The `(standalone).html` file is the bundled build that the backend serves; it's not regenerated automatically, so mirror any logic changes into it too.

---

## How the backend wiring works

`backend/app/main.py` does two things:

- Serves the API: `GET /v1/benchmarks/latest` (see `app/routers/benchmarks.py`), returning the current rows shaped per `app/schemas.py`, with an `X-Data-Refreshed-At` header once data has been fetched.
- Refreshes the data: at startup and then every 24 h, an in-process task (`app/refresh.py`) picks the newest model in each tracked family and fills in public scores. See **Data & accuracy** below.
- Serves the dashboard: `GET /` returns `LLM Benchmark Dashboard (standalone).html` directly, so the page and the API share an origin.

The dashboard's `BENCHMARK_API_URL` is set to the relative path `/v1/benchmarks/latest`, so it resolves against whatever origin serves the page — no host/port to hardcode. On load it shows a **Loading…** badge, then flips to **Live** once the fetch resolves. If the API is unreachable, it falls back to the bundled snapshot and shows **Snapshot (API unreachable)**.

Useful checks while the server is running:

- `curl http://127.0.0.1:8420/health` — liveness check, last refresh time and per-source status
- <http://127.0.0.1:8420/docs> — interactive API docs

See **[API Integration Guide](docs/API-Integration-Guide.md)** for the exact response shape, a field-by-field table, CORS notes, timestamp handling, and an optional daily auto-refresh snippet.

---

## Data & accuracy

**Live data refreshes daily.** The backend tracks one model per family, including GPT Astra and Sol for OpenAI and Claude Fable, Sonnet and Opus for Anthropic. Each row uses the newest model in the [Models.dev](https://models.dev/api.json) catalogue that matches the family's pattern in `backend/app/labs.toml`. Scores come from public sources, with no API keys:

| Field | Source |
|---|---|
| Models, release date, context, cost | Models.dev (cost = input and output prices blended 3:1) |
| Overall | LMArena text leaderboard (Elo), via its Hugging Face dataset |
| Vision | LMArena vision leaderboard (Elo) |
| Reasoning | Text Arena Math rating from the style-controlled leaderboard |
| Coding | SWE-bench Verified (currently has no results for the newest models) |
| Long-context, speed | No keyless public source; shown as `—` |

No number is ever guessed or borrowed from another model: a score no source publishes shows as `—`, and that model is left out of that tab's ranking. When a source only lists a model with an effort or thinking setting (e.g. `Claude Fable 5.2 (Max)`), that score is used and the side panel says which variant it came from. Models in preview get a small "preview" tag. Scores are directional, not exact: harnesses differ between sources.

If a source fails, its fields keep their last fetched values for the same model; if the whole refresh fails, the last good result stays. Each good refresh is saved to `backend/data/latest.json` (gitignored) and loaded at startup. The bundled snapshot in `app/data.py` is only served before the first successful refresh.

**Add a lab or fix a renamed model line** by editing `backend/app/labs.toml`: one `[[lab]]` entry per lab with its Models.dev provider key in `vendor` and a `flagship` regex (`hue` is optional; labs without one get a free colour automatically). Add non-overlapping regexes to the optional `families` array for additional rows from the same lab. The change applies at the next refresh; restart the backend to apply it now. If a pattern stops matching, the affected family keeps its last fetched row and a warning naming the lab and pattern appears in the server log.

Environment variables:

- `MODEL_METRICS_REFRESH=0` turns the background refresh off (the API then serves `latest.json` or the snapshot).
- `MODEL_METRICS_DATA_PATH` stores `latest.json` somewhere else.

The offline `(standalone).html` file opened from disk always shows the curated snapshot built into the page.

---

## Project structure

```text
LLM Benchmark Dashboard.dc.html            # Editable source (template + logic)
LLM Benchmark Dashboard (standalone).html  # Bundled, offline-ready build
docs/API-Integration-Guide.md              # How to connect a live backend
backend/                                   # FastAPI app serving live benchmark data
  app/main.py                              # App entrypoint, CORS, /health, refresh loop
  app/routers/benchmarks.py                # GET /v1/benchmarks/latest
  app/labs.toml                            # Tracked labs and their flagship patterns
  app/labs.py                              # Config loader and automatic hues
  app/sources/                             # One fetcher per public source
  app/naming.py                            # Model name normalisation, variant matching
  app/selection.py                         # Newest flagship per lab
  app/merge.py                             # Builds a row from catalogue entry + scores
  app/refresh.py                           # Daily refresh, fallbacks, latest.json
  app/data.py                              # Snapshot served before the first refresh
  app/schemas.py                           # Pydantic response schema
  data/latest.json                         # Last good refresh (gitignored)
  tests/                                   # pytest suite (fixtures, no live network)
```

---

## License

MIT — do what you like, no warranty.
