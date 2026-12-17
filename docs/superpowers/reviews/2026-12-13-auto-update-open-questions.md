# Auto-updating frontier models: open questions for the owner

Date: 2026-12-13
Branch: `feat/auto-update-frontier-models`
Context: `docs/superpowers/specs/2026-12-12-auto-update-frontier-models-design.md` (see "Builder decisions")

These are choices the builder made in your absence or gaps it could not close. Each has a
default that is already implemented, so nothing is blocked. Tick a box or write your answer
under each one.

---

The [Models.dev implementation summary](../../models-dev-catalogue-implementation-2026-12-14.md)
records the subsequent catalogue and Reasoning source changes.

## Decisions to confirm

### 1. Anthropic's flagship line: Fable or Opus?

- **Implemented:** `^Claude Fable \d+(\.\d+)?( Preview)?$`, which picks **Claude Fable 5.2** today.
- **Why:** OpenRouter describes Fable as "Anthropic's most capable model", priced at the top tier
  ($8 / $40 per 1M). Opus 5.5 is described as "Anthropic's flagship model" but costs half as much.
  Mythos is the same model as Fable behind a verification programme, so it is excluded.
- **Alternative:** `^Claude Opus …` (Opus 5.5 today). That is a one-line edit in `backend/app/labs.toml`.
- [x] Keep Fable
- [ ] Switch to Opus
- Answer: keep Fable (owner, 2026-12-13).

### 2. Google's flagship line: Argon, Carbon, or both?

- **Implemented:** `^Gemini \d+(\.\d+)? (Argon|Carbon)( Preview)?$`, so the newer of the two wins.
  That is **Gemini 4 Carbon** today.
- **Why:** both are at the top price tier ($4 / $20). OpenRouter calls Argon "Google's flagship
  reasoning model" and Carbon "a frontier Gemini 4 model". Carbon is newer and ranks #1 on LMArena.
- **Risk:** if Google releases a new Argon after Carbon, the row switches to Argon.
- [ ] Keep "newest of Argon or Carbon"
- [x] Argon only
- [ ] Carbon only
- Answer: Argon only (owner, 2026-12-13). Pattern is now `^Gemini \d+(\.\d+)? Argon( Preview)?$`, which picks Gemini 4 Argon.

### 3. Coding has no current data. Keep SWE-bench Verified?

- **Implemented:** SWE-bench Verified (`leaderboards.json`, board "Verified"), as the spec requires.
- **Problem:** the newest Verified result is from 2026-02-26, and none of today's flagships is
  listed. The Coding tab therefore shows "No data yet" for every model, and stays that way unless
  submissions resume.
- **Possible replacements** (none is implemented; each would need the tab's label changed):
  - Artificial Analysis *Coding* Index, from the same OpenRouter feed. It is `null` for all
    current flagships today, so it does not help yet.
  - Another public agentic-coding leaderboard, which would need the same verification as
    Task 1: keyless access, terms, update cadence.
- [ ] Keep SWE-bench Verified and accept an empty tab
- [ ] Look for a replacement source (name it):
- [ ] Hide the Coding tab while it has no data
- Answer:

### 4. Reasoning = Artificial Analysis Intelligence Index: acceptable?

- **Implemented:** `benchmarks.artificial_analysis.intelligence_index` from OpenRouter's model list.
  When the data comes from a refresh, the tab's label reads "Artificial Analysis Intelligence Index".
- **Check:** this is Artificial Analysis data republished by OpenRouter. Their public pages allow
  free use with attribution, and the label and footer give it. Confirm you are happy relying on it.
- [ ] Accept
- [ ] Drop it (Reasoning becomes `—`)
- Answer:

### 5. Vision = LMArena vision Elo: acceptable?

- **Implemented:** LMArena's `vision` leaderboard, `overall` category. This is an Elo, not a
  percentage, so when the data comes from a refresh the tab reads "LMArena vision Elo".
- [ ] Accept
- [ ] Prefer a percentage benchmark (name it):
- Answer:

### 6. Arena view: plain or style-controlled?

- **Implemented:** the HF dataset's `text` config, the plain leaderboard. The spec says to use the
  site's default view, but `lmarena.ai` returns 403 to scripts, so the default could not be
  checked. If the site's default is style control, switch to `text_style_control` in
  `backend/app/sources/scores.py`.
- [ ] Keep `text`
- [ ] Switch to `text_style_control`
- Answer:

---

## Known gaps (no decision needed unless you want a change)

- **Long-context and Speed:** no keyless public source was found. OpenRouter's
  `throughput_last_30m` is `null` for every endpoint sampled. Both stay `—`.
- **Meta's overall score is `—`.** LMArena lists `Llama 4 Maverick 17B 128E Instruct`, while the
  catalogue says `Llama 4 Maverick`. Size words such as `17B` are deliberately kept during matching,
  because they separate siblings (`Qwen3 30B` vs `Qwen3 235B`). A per-lab alias list could fix this
  if you want it.
- **Arena scores usually come from a variant.** Most current models appear on Arena only with an
  effort suffix (`Claude Fable 5.2 (Max)`). Those scores are used, and the side panel shows "via …"
  under them, as the spec's variant policy allows.
- **Release date = OpenRouter listing date.** This is not the lab's announcement date. It can lag
  by a few days.
- **The dashboard's built-in snapshot still has 15 rows.** The backend's snapshot was cut to one
  per lab (10). Only the offline page shows the 15.
  - [ ] Cut the page's built-in `MODELS` to the same 10 rows
- **Offline check was done over a local static server.** The browser tool blocks `file:` URLs.
  Opening the standalone file from disk by hand is still worth one look.

## Departures from the plan (for awareness)

- `httpx2` kept as a dev dependency. Starlette's `TestClient` prefers it, and removing it causes
  deprecation warnings.
- `LabConfig` gained a `vendor` field (OpenRouter author slug), so fine-tunes from other vendors
  cannot match a lab's pattern.
- Effort ranks extended for Arena's labels: low 1, medium 2, high 3, xhigh 4, max 5,
  thinking/reasoning 6 and up.
- New `MODEL_METRICS_DATA_PATH` environment variable; tests use it to stay hermetic.
- `X-Data-Refreshed-At` is listed in CORS `expose_headers`, or browsers hide it from a
  cross-origin page.
- The standalone build's template was regenerated from `.dc.html`, because its embedded logic was
  older and crashed on `null` scores. The bundled fonts and runtime are unchanged.
- The "Daily API sync coming soon" pill and the "next milestone" footer text were removed or
  reworded, now that the sync exists.
