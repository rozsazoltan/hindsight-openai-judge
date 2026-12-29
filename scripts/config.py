"""Shared paths and pinned upstream version for the benchmark launcher."""

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
UPSTREAM_URL = "https://github.com/hindsightai/hindsight.git"
UPSTREAM_COMMIT = "f96517530ee95852d5a47dcee320c6f61d1c493a"
MANAGED_CHECKOUT = ROOT / ".upstream" / "hindsight"
PATCH = ROOT / "patches" / "hindsight-openai-judge.patch"
EVALS = Path("hindsight-system-evals")
TARGET = EVALS / "hindsight_system_evals" / "judge.py"
ENV_FILE = ROOT / ".env"
RESULTS = ROOT / "results"
DEFAULT_API_URL = "http://127.0.0.1:8890"
