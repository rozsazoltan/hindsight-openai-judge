"""Install Hindsight System Evals and its OpenAI-compatible judge patch."""

from __future__ import annotations

import argparse
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from config import (
    ENV_FILE, EVALS, MANAGED_CHECKOUT, PATCH, ROOT, TARGET,
    UPSTREAM_COMMIT, UPSTREAM_URL,
)


def git(root: Path, *args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["git", "-C", str(root), *args],
        capture_output=True,
        text=True,
        check=False,
    )


def fetch_checkout(root: Path) -> None:
    """Fetch the exact tested commit; move it into place only on success."""
    root.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="hindsight-", dir=root.parent) as temp:
        checkout = Path(temp) / "checkout"
        checkout.mkdir()
        for args in [
            ("init", "--quiet"),
            ("remote", "add", "origin", UPSTREAM_URL),
            ("fetch", "--depth=1", "origin", UPSTREAM_COMMIT),
            ("checkout", "--detach", UPSTREAM_COMMIT),
        ]:
            subprocess.run(["git", "-C", str(checkout), *args], check=True)
        checkout.rename(root)


def create_env() -> None:
    # Preserve credentials and settings across repeated installs.
    try:
        with ENV_FILE.open("x", encoding="utf-8") as file:
            file.write((ROOT / ".env.example").read_text(encoding="utf-8"))
        print("Created .env. Set your judge API key before running the benchmark.")
    except FileExistsError:
        print("Existing .env preserved.")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--hindsight-root", type=Path, help="Optional existing checkout; otherwise use the managed checkout.")
    parser.add_argument("--check-only", action="store_true", help="Check an installed checkout without changing files.")
    parser.add_argument("--skip-sync", action="store_true", help="Do not run uv sync.")
    args = parser.parse_args()
    managed = args.hindsight_root is None
    root = (MANAGED_CHECKOUT if managed else args.hindsight_root).expanduser().resolve()
    if not shutil.which("git"):
        parser.error("Git is required on PATH.")
    if not args.check_only and not args.skip_sync and not shutil.which("uv"):
        parser.error("uv is required on PATH.")
    if managed and not root.exists():
        if args.check_only:
            parser.error("Managed checkout is not installed yet. Run ./install.sh or .\\install.ps1 first.")
        print(f"Installing pinned Hindsight commit {UPSTREAM_COMMIT}", flush=True)
        fetch_checkout(root)
    if not (root / TARGET).is_file() or not (root / EVALS / "pyproject.toml").is_file():
        parser.error("Expected a complete Hindsight checkout.")
    top = git(root, "rev-parse", "--show-toplevel")
    if top.returncode or Path(top.stdout.strip()).resolve() != root:
        parser.error("A Git checkout of Hindsight is required.")
    if managed:
        revision = git(root, "rev-parse", "HEAD")
        if revision.returncode or revision.stdout.strip() != UPSTREAM_COMMIT:
            parser.error("Managed checkout is not at the pinned commit. Resolve manually; no reset was performed.")
    tracked = git(root, "ls-files", "--error-unmatch", TARGET.as_posix(), (EVALS / "pyproject.toml").as_posix())
    if tracked.returncode:
        parser.error("Expected target files must be tracked by Git.")

    check = git(root, "apply", "--check", str(PATCH))
    if check.returncode:
        reverse = git(root, "apply", "--reverse", "--check", str(PATCH))
        if reverse.returncode:
            print("Patch does not match your checkout. No changes made to target files.", file=sys.stderr)
            print(check.stderr, file=sys.stderr)
            return 1
        print("Patch already applied.")
    else:
        print("Patch applies cleanly.")
        if not args.check_only:
            result = git(root, "apply", str(PATCH))
            if result.returncode:
                print(result.stderr, file=sys.stderr)
                return result.returncode
            print("Patch applied.")
    if args.check_only:
        return 0
    if not args.skip_sync:
        try:
            subprocess.run(["uv", "sync"], cwd=root / EVALS, check=True)
        except (OSError, subprocess.CalledProcessError) as exc:
            print(f"Patch is installed, but uv sync failed: {exc}", file=sys.stderr)
            print("Fix dependency setup and rerun the installer.", file=sys.stderr)
            return 1
    create_env()
    print("Installation complete. Configure .env, then run ./bench.sh smoke or .\\bench.ps1 smoke.")
    if not managed:
        print(f"Custom checkout: pass --hindsight-root {root} before the bench subcommand.")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (OSError, subprocess.CalledProcessError) as exc:
        print(f"Installation failed: {exc}", file=sys.stderr)
        raise SystemExit(1) from exc
