# Models.dev catalogue implementation

Implementation date: 2026-12-14

PR #1 uses Models.dev provider keys, exact release dates, context limits,
base prices per million tokens, and model-level open-weights status.
Google retains the owner-selected Argon line through an explicit lab-level
opt-in because Models.dev marks Gemini 4 Argon deprecated. Meta selects
Muse Wonder. [Models.dev API](https://github.com/anomalyco/models.dev#api)

Reasoning now uses Text Arena Math from the style-controlled leaderboard.
The bundled dashboard and API document that score. On startup, legacy
saved rows keep their other scores while the old reasoning index and its
source status are cleared. [Arena dataset](https://huggingface.co/datasets/lmarena-ai/leaderboard-dataset)

A live refresh saved one row for each of the ten tracked labs and reported
success for all five sources. The CI workflow verifies the backend on
Python 3.10 and 3.14.
