# Backend CI implementation

Implementation date: 2026-12-14

The [CI workflow](../.github/workflows/ci.yml) runs on pull requests and
pushes to `main`. It runs the backend test suite on Ubuntu with Python 3.10
and 3.14, covering the minimum supported version and the current stable
Python series used for local verification. Both jobs install the exact uv
version used locally and run `uv run --locked pytest -q` from `backend/`.

The workflow uses a read-only repository token and pins checkout and uv setup
to their release commits. [Checkout release](https://github.com/actions/checkout/releases/tag/v7.0.1) · [setup-uv release](https://github.com/astral-sh/setup-uv/releases/tag/v10.4.2)

Local validation passed with actionlint and all 63 backend tests on both
Python versions. The GitHub-hosted run is pending.
