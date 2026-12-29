"""Offline regression tests for the managed installer and benchmark launcher."""

from __future__ import annotations

import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import benchmark
import install


class WorkflowTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)

    def test_pinned_fetch_from_local_git(self):
        upstream = self.root / "upstream"
        upstream.mkdir()
        subprocess.run(["git", "init", "-q", str(upstream)], check=True)
        (upstream / "marker").write_text("pinned", encoding="utf-8")
        subprocess.run(["git", "-C", str(upstream), "add", "marker"], check=True)
        subprocess.run(["git", "-C", str(upstream), "-c", "user.name=Test", "-c",
                        "user.email=test@example.invalid", "commit", "-qm", "test"], check=True)
        revision = subprocess.check_output(["git", "-C", str(upstream), "rev-parse", "HEAD"], text=True).strip()
        dest = self.root / "managed" / "hindsight"
        with patch.object(install, "UPSTREAM_URL", str(upstream)), patch.object(install, "UPSTREAM_COMMIT", revision):
            install.fetch_checkout(dest)
        self.assertEqual((dest / "marker").read_text(), "pinned")
        self.assertEqual(install.git(dest, "rev-parse", "HEAD").stdout.strip(), revision)

    def test_env_not_overwritten(self):
        (self.root / ".env.example").write_text("example", encoding="utf-8")
        env = self.root / ".env"
        with patch.object(install, "ROOT", self.root), patch.object(install, "ENV_FILE", env):
            install.create_env()
            self.assertEqual(env.read_text(), "example")
            env.write_text("custom", encoding="utf-8")
            install.create_env()
            self.assertEqual(env.read_text(), "custom")

    def test_preflight_failure_stops_run(self):
        self.prepare_fake_checkout()
        with patch.object(benchmark, "MANAGED_CHECKOUT", self.root), patch.object(benchmark, "RESULTS", self.root / "results"), patch.object(
            benchmark, "run_uv", return_value=3
        ) as uv, patch.object(sys, "argv", ["bench", "run", "candidate"]):
            self.assertEqual(benchmark.main(), 3)
            uv.assert_called_once()
            self.assertFalse((self.root / "results").exists())

    def test_run_routes_options_and_output(self):
        self.prepare_fake_checkout()
        with patch.object(benchmark, "MANAGED_CHECKOUT", self.root), patch.object(benchmark, "RESULTS", self.root / "results"), patch.object(
            benchmark, "run_uv", return_value=0
        ) as uv, patch.object(sys, "argv", ["bench", "run", "candidate", "--api-url", "http://localhost:9000", "--full", "--case", "example"]):
            self.assertEqual(benchmark.main(), 0)
            self.assertEqual(uv.call_count, 2)
            args = uv.call_args.args[1]
            self.assertEqual(args[:2], ["pytest", "evals/retain"])
            self.assertIn("http://localhost:9000", args)
            self.assertIn(str(self.root / "results" / "candidate.json"), args)
            self.assertIn("--full", args)
            self.assertIn("example", args)

    def test_existing_report_is_protected(self):
        self.prepare_fake_checkout()
        results = self.root / "results"
        results.mkdir()
        (results / "candidate.json").write_text("original")
        with patch.object(benchmark, "MANAGED_CHECKOUT", self.root), patch.object(benchmark, "RESULTS", results), patch.object(
            benchmark, "run_uv"
        ) as uv, patch.object(sys, "argv", ["bench", "run", "candidate"]):
            with self.assertRaisesRegex(ValueError, "already exists"):
                benchmark.main()
            uv.assert_not_called()
            self.assertEqual((results / "candidate.json").read_text(), "original")

    def test_run_uv_uses_local_env(self):
        env = self.root / ".env"
        env.write_text("HINDSIGHT_EVAL_JUDGE_PROVIDER=openai")
        with patch.object(benchmark, "ENV_FILE", env), patch.dict(os.environ, {"HINDSIGHT_EVAL_JUDGE_PROVIDER": "vertexai"}), patch.object(
            benchmark.subprocess, "run", return_value=subprocess.CompletedProcess([], 0)
        ) as run:
            self.assertEqual(benchmark.run_uv(self.root, ["pytest"]), 0)
            self.assertEqual(run.call_args.args[0], ["uv", "run", "--env-file", str(env), "pytest"])
            self.assertNotIn("HINDSIGHT_EVAL_JUDGE_PROVIDER", run.call_args.kwargs["env"])

    def test_compare_routes_reports(self):
        self.prepare_fake_checkout()
        results = self.root / "results"
        results.mkdir()
        for label in ["a", "b"]:
            (results / f"{label}.json").write_text("{}")
        with patch.object(benchmark, "MANAGED_CHECKOUT", self.root), patch.object(benchmark, "RESULTS", results), patch.object(
            benchmark, "run_uv", return_value=0
        ) as uv, patch.object(sys, "argv", ["bench", "compare", "a", "b"]):
            self.assertEqual(benchmark.main(), 0)
            uv.assert_called_once_with(self.root / benchmark.EVALS,
                                       ["eval-table", str(results / "a.json"), str(results / "b.json")], use_env=False)

    def prepare_fake_checkout(self):
        target = self.root / benchmark.TARGET
        target.parent.mkdir(parents=True)
        target.touch()


if __name__ == "__main__":
    unittest.main(verbosity=2)
