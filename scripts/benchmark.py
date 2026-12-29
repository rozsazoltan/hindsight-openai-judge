"""Run official Hindsight evals from this repository, with automatic judge preflight."""

from __future__ import annotations

import argparse
import os
import re
import subprocess
import sys
from pathlib import Path

from config import DEFAULT_API_URL, ENV_FILE, EVALS, MANAGED_CHECKOUT, RESULTS, ROOT, TARGET

SUITES = ("retain", "recall", "reflect", "consolidation", "refresh-pages", "all")


def report(label: str) -> Path:
    if not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9._-]{0,79}", label):
        raise ValueError("Result labels must be 1–80 letters, digits, dots, underscores or hyphens.")
    # Avoid Windows device names (even with a .json suffix).
    if label.split(".")[0].upper() in {"CON", "PRN", "AUX", "NUL", *[f"COM{i}" for i in range(1, 10)], *[f"LPT{i}" for i in range(1, 10)]}:
        raise ValueError("Result label is a reserved Windows filename.")
    return RESULTS / f"{label}.json"


def run_uv(evals: Path, args: list[str], *, use_env: bool = True) -> int:
    command = ["uv", "run"]
    environment = None
    if use_env:
        if not ENV_FILE.is_file():
            raise ValueError("Missing .env. Run ./install.sh or .\\install.ps1 and configure the judge.")
        command += ["--env-file", str(ENV_FILE)]
        # uv gives inherited variables precedence over the env file. Make this
        # repository's file authoritative for judge configuration.
        environment = {key: value for key, value in os.environ.items()
                       if not key.upper().startswith("HINDSIGHT_EVAL_JUDGE_")}
    return subprocess.run([*command, *args], cwd=evals, env=environment, check=False).returncode


def smoke(evals: Path) -> int:
    return run_uv(evals, ["python", str(ROOT / "scripts" / "smoke_test.py")])


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--hindsight-root", type=Path, default=MANAGED_CHECKOUT)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("smoke", help="Preflight the independent judge only.")
    run = commands.add_parser("run", help="Run the official eval suite.")
    run.add_argument("label", help="Output filename stem, e.g. lfm-q8.")
    run.add_argument("--api-url", default=DEFAULT_API_URL, help="Hindsight server URL (not judge URL).")
    run.add_argument("--suite", choices=SUITES, default="retain")
    run.add_argument("--full", action="store_true")
    run.add_argument("--case", help="Optional pytest -k expression.")
    run.add_argument("--fail-fast", action="store_true")
    run.add_argument("--skip-smoke", action="store_true", help="Skip automatic judge preflight.")
    compare = commands.add_parser("compare", help="Compare saved results with upstream eval-table.")
    compare.add_argument("labels", nargs="+")
    args = parser.parse_args()
    root = args.hindsight_root.expanduser().resolve()
    evals = root / EVALS
    if not (root / TARGET).is_file():
        parser.error("Hindsight evals not installed. Run ./install.sh or .\\install.ps1 first.")
    if args.command == "smoke":
        return smoke(evals)
    if args.command == "compare":
        if len(args.labels) < 2:
            parser.error("Provide at least two result labels.")
        reports = [report(label) for label in args.labels]
        for path in reports:
            if not path.is_file():
                raise ValueError(f"No report: {path}")
        return run_uv(evals, ["eval-table", *map(str, reports)], use_env=False)

    output = report(args.label)
    if output.exists():
        raise ValueError(f"Result already exists: {output}. Choose a new label.")
    if not args.skip_smoke:
        code = smoke(evals)
        if code:
            print("Judge preflight failed. Benchmark not started.", file=sys.stderr)
            return code
    RESULTS.mkdir(parents=True, exist_ok=True)
    pytest_args = [
        "pytest", "evals" if args.suite == "all" else f"evals/{args.suite}",
        "--api-url", args.api_url, "--output", str(output),
        "--durations=0", "--tb=short",
    ]
    if args.full:
        pytest_args.append("--full")
    if args.case:
        pytest_args += ["-k", args.case]
    if args.fail_fast:
        pytest_args += ["-x"]
    return run_uv(evals, pytest_args)


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (OSError, ValueError) as exc:
        print(f"Benchmark launcher: {exc}", file=sys.stderr)
        raise SystemExit(1) from exc
