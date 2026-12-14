# Auto-updating frontier models — design

Date: 2026-12-12
Status: awaiting owner approval (builder check done)

## Intent

The dashboard should stay current without hand edits. Today every model and score is typed into
`backend/app/data.py` (`SNAPSHOT_MODELS`), so the "Live" badge only means "the page reached our own
backend", not "the data is fresh". The newest entries are from June 2026 and already stale.

The goal is a dashboard the owner can leave running and trust: when a tracked lab ships a new
flagship, it appears on its own, with whatever scores are publicly available.

## Decisions made with the owner

- **What counts as "frontier":** the newest flagship model from each lab the owner tracks.
  One row per lab. The chart therefore shrinks from 15 rows to one per tracked lab (10 today):
  secondary models (Sonnet, o4, DeepSeek R2, Gemini Flash, Llama Maverick) drop off.
- **How the flagship is chosen:** a short, hand-editable list of tracked labs, each with a
  flagship name pattern (Approach B below).
- **Accepted design points** (proposed and approved):
  - The backend refreshes once a day from public sources and keeps the last good result if a
    fetch fails.
  - A score no source has published shows as `—`, and that model is left out of that tab's
    ranking. No value is ever guessed.
  - New labs get a colour automatically. Colours the owner has already set are kept.
  - The dashboard shows when the data was last refreshed successfully.
  - The offline standalone HTML stays a frozen snapshot, regenerated only on request.

## Goals

- New flagships from tracked labs appear within a day of being listed by a source.
- Each row shows every metric a public source provides; missing ones are explicit (`—`).
- A failed or changed source degrades to "slightly stale", never to a broken page or a missing lab.
- Adding/removing a lab, or fixing a renamed model line, is a one-line edit in one file.

## Non-goals

- Producing our own benchmark numbers or composite scores.
- Tracking more than one model per lab.
- Historical charts / score history.
- Auto-updating the standalone HTML file.

## Anti-goals (failure even if it "works")

- Showing invented, interpolated or carried-over-from-another-model numbers as real scores.
- A mini/preview/distilled model silently replacing a lab's flagship.
- A lab's row vanishing without a log line explaining why.
- Requiring an API key or paid service to run the dashboard.

## Approaches considered

| | Approach | Trade-off | Verdict |
|---|---|---|---|
| A | Fully automatic: each lab's highest-Arena-Elo model from roughly the last 6 months | No upkeep, but a new flagship is missing until Arena ranks it, and mid-tier models can briefly outrank it | Rejected |
| **B** | **Tracked-labs config with a flagship name pattern per lab; pick newest match daily** | **Immediate, predictable, no minis; a lab renaming its line needs a one-line edit** | **Chosen** |
| C | Ask Claude to choose each lab's flagship from fetched lists | Handles renames, but needs an API key, costs per refresh, and is non-deterministic | Rejected |

## Design

### 1. Tracked labs config — `backend/app/labs.toml` (new)

One entry per lab. Example shape (the patterns here are illustrative, and the builder confirms
them against real catalogue names):

```toml
[[lab]]
name = "Anthropic"
hue = 35
open = false
flagship = "^Claude Opus"          # regex matched against the catalogue's model name
exclude = ["(?i)\\bmini\\b"]       # optional: names matching any of these are skipped (never "preview")

[[lab]]
name = "Google"
hue = 220
open = false
flagship = "^Gemini [0-9.]+ Pro$"
```

- `hue` is optional. *(Builder's call, recorded by designer.)* If it is omitted, labs without a hue are
  processed in alphabetical order. Each gets the hue at the centre of the widest gap remaining on
  the 0–360° wheel. There is no minimum distance and nothing is written back. Colours are stable
  across restarts. They can shift when the config is edited, and the fix is to set `hue`
  explicitly in the config.
- The seed file contains the 10 labs and hues currently in `SNAPSHOT_MODELS`.

**Previews count as flagships** *(owner's decision)*. A "Preview" release that matches the lab's
`flagship` pattern is eligible. If it is the newest match, it becomes that lab's row. The row is
marked `preview: true`, and the dashboard shows a small "preview" tag next to the name
*(designer's call)*. When the final release is listed it is newer, so it replaces the preview
automatically.

### 2. Sources — `backend/app/sources/` (new package)

One module per source. Each returns a partial record keyed by a normalised model name, and has
no knowledge of the others.

| Field(s) | Intended source | Notes |
|---|---|---|
| name, lab, released, context, cost | A public model catalogue (candidate: OpenRouter's model list) | Also the source used for flagship discovery |
| overall | Arena leaderboard published data | |
| coding | SWE-bench Verified leaderboard | |
| reasoning, vision, longctx, speed | Best available public source per field, or none | Allowed to stay empty |

**Variant matching** *(owner's decision)*. A source's score counts for the flagship when the entry
is the *same model*: a reasoning/thinking mode, an effort setting, or a dated version of it. A
smaller or different sibling (mini, flash, nano, lite, distilled and similar) never counts. When a
source has several same-model variants, take the **default setting** (no thinking or effort
suffix). If there is none, take the variant closest to default (lowest effort, no thinking), never
the best score. For each score field, the variant actually used is recorded (`variants`, a map of
field → source entry name). The dashboard's side panel shows it under the score, e.g.
"Opus 5.5 (thinking)".

**Which entry counts, when a source has several** *(designer's call)*:
- `overall`: Arena's main text leaderboard, default view. Not the vision or webdev boards, and not
  the style-control view unless that is the default.
- `coding`: a standard-harness SWE-bench Verified result if one exists for the model, since it is
  comparable across models. Otherwise the best verified submission that uses the model. Never
  lab-reported numbers.
- `cost`: input and output prices blended **3:1** (input:output). The Cost panel's label says
  "blended 3:1 in:out". This is arithmetic on published prices, not a benchmark score.
- If a single benchmark is used for a tab that is labelled as a composite (Reasoning, Vision,
  Long-Context), the tab's unit label is changed to name that benchmark.

**The builder must verify each candidate source before relying on it**: that it is reachable
without a key, what fields it actually exposes, its update cadence, and its terms of use. Any field
without an acceptable source stays `null`. That is an accepted outcome, not a blocker.

### 3. Refresh job

- Runs at backend startup, then every 24 h in-process (asyncio task in `main.py` lifespan; no new
  infrastructure).
- Steps: fetch catalogue → for each lab, filter by `flagship`/`exclude` → pick the newest by
  release date → merge in scores from the other sources by matched name → validate → swap in.
- **Name matching** across sources uses a normalised key (lower-case, strip vendor prefix,
  punctuation and date suffixes). Unmatched models keep `null` for that source's fields and log
  at INFO.
- **Last-known-good:** each successful refresh is written to `backend/data/latest.json`
  (gitignored). On startup the backend loads this file first, so it serves data immediately. If
  it is missing, the backend falls back to `SNAPSHOT_MODELS`.
- **Per-source failure:** if one source fails, its fields keep the values from the previous good
  *fetched* result for the same model id. Other sources still update.
- **Snapshot data is never mixed with fetched data** *(designer's call)*. `SNAPSHOT_MODELS` is only
  shown when nothing has been fetched yet: no `latest.json` and the first refresh failed. The
  dashboard then shows the "Snapshot" badge. Snapshot values are never used to fill gaps in
  fetched rows. `SNAPSHOT_MODELS` is cut to one flagship per lab (10 rows) to match the new rule,
  and the existing test asserting 15 is updated.
- **No match for a lab:** keep that lab's last known flagship and log a WARNING naming the lab
  and pattern.

### 4. API changes — `schemas.py`, `routers/benchmarks.py`

- Score fields (`overall`, `coding`, `longctx`, `reasoning`, `vision`, `context`, `cost`, `speed`)
  become `float | None` / `int | None`.
- `released` stays a human label ("Nov 2026") for compatibility; also add `released_at`
  (ISO date) used for "newest" comparisons.
- New optional fields: `preview: bool` (default `false`) and `variants: dict[str, str]`
  (default empty).
- Endpoint response stays a JSON array of models (unchanged shape, so old dashboards keep working).
  Refresh metadata goes in a response header, `X-Data-Refreshed-At` (ISO 8601 UTC). `None` before
  the first successful refresh.
- `/health` adds `last_refresh` and per-source status (ok / failed + time).

### 5. Dashboard changes — `LLM Benchmark Dashboard.dc.html`

- Each tab's ranking filters out models whose metric is `null` before sorting/formatting
  (currently `sort` and `toFixed` at lines ~325–335 would break on `null`).
- A model with no value for the current tab is not drawn there. The side panel still lists it,
  showing `—` (that path already handles missing values).
- The badge reads e.g. `Live · updated 12 Dec 09:00` from `X-Data-Refreshed-At`.
- Rows with `preview: true` show a small "preview" tag next to the model name.
- The side panel shows the source variant under any score taken from a variant.
- Legend/colour logic is unchanged: it already keys off `hue`.
- The standalone HTML is not rebuilt as part of this work, though this logic change should be mirrored
  there per the README's convention, so the backend-served page also handles `null`.

## Constraints

- Python ≥3.10, FastAPI, existing `uv` setup. HTTP client: `httpx` (add as a runtime dependency).
- No API keys, no paid services, no new processes or schedulers.
- Must keep working offline from snapshot data (existing behaviour).

## Testing

- Unit tests with recorded source fixtures (no live network in tests): flagship selection
  (newest match wins, previews eligible and flagged, excludes respected, no-match keeps previous),
  variant matching (default variant preferred over higher-scoring ones; siblings rejected),
  name normalisation, merge,
  per-source failure fallback, `null` handling in the schema.
- Router test: `X-Data-Refreshed-At` present after refresh; response still a plain list.

## Left to the builder

- Exact sources for `reasoning`, `vision`, `longctx` and `speed` (or none), after verification.
- The exact flagship regex for each seed lab, checked against real catalogue names.
- Normalisation rules beyond the basics above.
- Logging format.

## Builder decisions (2026-12-13)

Verified by fetching each source without a key on 2026-12-13. Fixtures in `backend/tests/fixtures/`
are trimmed copies of those real responses.

### Sources

| Field | Source and URL | Fields used | Cadence / terms |
|---|---|---|---|
| catalogue (name, released_at, context, cost) | OpenRouter model list, `GET https://openrouter.ai/api/v1/models` | `id` (vendor slug before `/`), `name` (strip `"Vendor: "`), `created` (unix time; used as the release date), `context_length`, `pricing.prompt` / `pricing.completion` ($ per token, × 1e6) | Live; public documented endpoint, no key. Ids with a `:` suffix (`:batch`, `:tee`) are serving variants and are skipped. |
| overall | LMArena leaderboard dataset on Hugging Face (`lmarena-ai/leaderboard-dataset`, config `text`, split `latest`), read as JSON through `https://datasets-server.huggingface.co/filter?...&where="category"='overall'` | `model_name`, `rating` | Republished every few days; CC-BY-4.0, not gated. The old `lmarena/arena-catalog` GitHub repo is archived (Dec 2025) and `lmarena.ai` returns 403 to scripts, so neither is used. The plain `text` config is used, not `text_style_control`, since the site's default view cannot be checked from a script. |
| vision | Same dataset, config `vision`, category `overall` | `model_name`, `rating` | Same. This is an Elo, so the Vision tab's unit label becomes "LMArena vision Elo". |
| reasoning | Artificial Analysis Intelligence Index, as embedded by OpenRouter in the same model list (`benchmarks.artificial_analysis.intelligence_index`) | that index | Live with the catalogue. A composite index, so the Reasoning tab's label names it. Attribution to Artificial Analysis is shown in the label. |
| coding | SWE-bench Verified, `https://raw.githubusercontent.com/SWE-bench/swe-bench.github.io/master/data/leaderboards.json` (board `"Verified"`) | `tags` `"Model: …"` (model id), `reasoning_effort`, `resolved`; a `"Mini: …"` tag marks the standard harness (mini-swe-agent) | **Stale:** the newest Verified result is from 2026-02-26 and no current flagship is listed, so `coding` is `null` for every row today. Kept because the spec names it and it fills in by itself if submissions resume. |
| longctx | none | | No keyless public source found. Stays `null`. |
| speed | none | | OpenRouter's per-endpoint `throughput_last_30m` is `null` for every endpoint sampled. Stays `null`. |

### Flagship patterns

Matched against the catalogue name with its `"Vendor: "` prefix removed, and only among models
whose id starts with the lab's `vendor` slug (added to the config so third-party fine-tunes such as
`"NVIDIA: Qwen…"` can never match). Each pattern allows an optional ` Preview` suffix.

| Lab | vendor | flagship | Selected today | Why this line |
|---|---|---|---|---|
| Anthropic | `anthropic` | `^Claude Fable \d+(\.\d+)?( Preview)?$` | Claude Fable 5.2 | Owner confirmed, 2026-12-13. Described as "Anthropic's most capable model"; top price tier. Mythos is the same model behind a verification programme. Opus is the cheaper tier. |
| OpenAI | `openai` | `^GPT-\d+(\.\d+)? Astra( Preview)?$` | GPT-6.3 Astra | "The flagship model in the GPT-6.3 series". "Astra Pro" is the same model with pro reasoning mode, so it is a variant, not a separate flagship. Sol and Terra are lower tiers. |
| Google | `google` | `^Gemini \d+(\.\d+)? Argon( Preview)?$` | Gemini 4 Argon | Described as "Google's flagship reasoning model" (owner's decision, 2026-12-13). Carbon, Neon and Hydrogen are other lines. |
| xAI | `x-ai` | `^Grok \d+(\.\d+)?( Preview)?$` | Grok 4.7 | "Multi-Agent" products are excluded by the anchor. |
| Meta | `meta-llama` | `^Llama \d+(\.\d+)? (Maverick\|Behemoth)( Preview)?$` | Llama 4 Maverick | Largest released Llama 4. |
| DeepSeek | `deepseek` | `^DeepSeek V\d+(\.\d+)? Pro( \d{4})?( Preview)?$` | DeepSeek V4 Pro 0813 | Pro is the large model; Flash is the small sibling. |
| Alibaba | `qwen` | `^Qwen ?\d+(\.\d+)? Max( \(\d{4}\))?( Preview)?$` | Qwen4 Max | "Flagship model in Alibaba's Qwen4 series". "Max Prime" is a throughput SKU. |
| Zhipu | `z-ai` | `^GLM[- ]?\d+(\.\d+)?( Preview)?$` | GLM 5.4 | Flash / FlashX / Prime / Turbo SKUs excluded by the anchor. |
| MiniMax | `minimax` | `^MiniMax M\d+(\.\d+)?( Preview)?$` | MiniMax M4 | |
| Mistral AI | `mistralai` | `^Mistral Large \d+( \d{4})?( Preview)?$` | Mistral Large 4 | |

### Normalisation and variants

- Lower-case; strip a `vendor/` or `Vendor: ` prefix; turn `-`, `_`, `(`, `)`, `,` into spaces; join
  version numbers written with a dash (`opus-4-5` → `opus 4.5`); drop date tokens (`20261105`,
  `2026-11-05`, a trailing 4-digit `1105`); collapse spaces.
- Size tokens (`17B`, `128E`) are kept, because they separate siblings (`Qwen3 30B` vs `Qwen3 235B`).
  As a result Arena's `Llama 4 Maverick 17B 128E Instruct` does not match the catalogue's
  `Llama 4 Maverick`, and Meta's `overall` is `null`.
- Variant ranks: default 0; effort low 1, medium 2, high 3, xhigh 4, max 5; thinking/reasoning 6
  (plus the effort level when both are present). Arena lists most current models only with an effort
  suffix (e.g. `Claude Fable 5.2 (Max)`), so those scores are used and recorded in `variants`.
- "Preview" is not a variant marker: a preview and its final release are different models.
