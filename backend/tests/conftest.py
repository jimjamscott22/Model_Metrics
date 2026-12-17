"""Keep tests hermetic: no background refresh, and never read a local latest.json."""

import os

os.environ["MODEL_METRICS_REFRESH"] = "0"
os.environ["MODEL_METRICS_DATA_PATH"] = os.path.join(os.path.dirname(__file__), "fixtures", "does-not-exist.json")
