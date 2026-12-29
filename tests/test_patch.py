"""Offline regression tests for the installed patch; no SDKs or network needed."""

from __future__ import annotations

import argparse
import asyncio
import importlib.util
import json
import os
import sys
import types
import unittest
from pathlib import Path
from unittest.mock import patch

TARGET = Path("hindsight-system-evals/hindsight_system_evals/judge.py")
MODULE_NAME = "_hindsight_openai_judge_under_test"


class FakeOpenAI:
    instances = []
    replies = []
    calls = []

    def __init__(self, **options):
        self.options = options
        self.closed = False
        self.loop = asyncio.get_running_loop()
        self.chat = types.SimpleNamespace(completions=self)
        self.instances.append(self)

    async def __aenter__(self):
        if self.closed:
            raise RuntimeError("Cannot enter a closed client")
        return self

    async def __aexit__(self, *exc):
        if asyncio.get_running_loop() is not self.loop:
            raise RuntimeError("Client closed on a different event loop")
        self.closed = True

    async def create(self, **kwargs):
        if self.closed or asyncio.get_running_loop() is not self.loop:
            raise RuntimeError("Cannot use a closed client or a different event loop")
        self.calls.append(kwargs)
        await asyncio.sleep(0)
        answer = self.replies.pop(0)
        if isinstance(answer, Exception):
            raise answer
        return types.SimpleNamespace(
            choices=[types.SimpleNamespace(message=types.SimpleNamespace(content=answer))]
        )


def verdict(value: bool) -> str:
    return json.dumps({"reasoning": "Synthetic test verdict.", "meets_criteria": value})


def load_judge(root: Path):
    # Stub external SDKs only while importing the patched module.
    google = types.ModuleType("google")
    genai = types.ModuleType("google.genai")
    genai.Client = object
    genai.types = types.SimpleNamespace(GenerateContentConfig=lambda **kwargs: kwargs)
    google.genai = genai
    openai = types.ModuleType("openai")
    openai.AsyncOpenAI = FakeOpenAI
    spec = importlib.util.spec_from_file_location(MODULE_NAME, root / TARGET)
    if spec is None or spec.loader is None:
        raise RuntimeError("Cannot load patched judge module.")
    module = importlib.util.module_from_spec(spec)
    with patch.dict(sys.modules, {"google": google, "google.genai": genai, "openai": openai, MODULE_NAME: module}):
        spec.loader.exec_module(module)
    return module


class JudgeTests(unittest.TestCase):
    judge = None

    def setUp(self):
        FakeOpenAI.instances.clear()
        FakeOpenAI.calls.clear()
        FakeOpenAI.replies.clear()
        env = patch.dict(os.environ, {
            "HINDSIGHT_EVAL_JUDGE_PROVIDER": "openai",
            "HINDSIGHT_EVAL_JUDGE_BASE_URL": "http://127.0.0.1:8888/v1",
            "HINDSIGHT_EVAL_JUDGE_MODEL": "provider/test-judge",
            "HINDSIGHT_EVAL_JUDGE_API_KEY": "fake-key",
        }, clear=True)
        env.start()
        self.addCleanup(env.stop)
        confirm = patch.object(self.judge, "_CONFIRMATIONS", 2)
        confirm.start()
        self.addCleanup(confirm.stop)

    def test_separate_loops_and_concurrent_confirmations(self):
        FakeOpenAI.replies.extend([verdict(True), verdict(False), verdict(False), verdict(False)])
        first = asyncio.run(self.judge.evaluate("Paris is in France.", "France"))
        second = asyncio.run(self.judge.evaluate("Paris is in France.", "Germany"))
        self.assertIs(first.meets_criteria, True)
        self.assertIs(second.meets_criteria, False)
        self.assertEqual(len(FakeOpenAI.instances), 4)
        self.assertEqual(len({id(client) for client in FakeOpenAI.instances}), 4)
        self.assertTrue(all(client.closed for client in FakeOpenAI.instances))
        self.assertIsNot(FakeOpenAI.instances[0].loop, FakeOpenAI.instances[1].loop)
        self.assertEqual(FakeOpenAI.calls[0]["model"], "provider/test-judge")
        self.assertEqual(FakeOpenAI.calls[0]["response_format"], {"type": "json_object"})
        self.assertEqual(FakeOpenAI.calls[0]["messages"][0]["role"], "system")
        self.assertEqual(FakeOpenAI.instances[0].options["base_url"], "http://127.0.0.1:8888/v1")

    def test_trap_confirmations(self):
        FakeOpenAI.replies.extend([verdict(True), verdict(False), verdict(False)])
        result = asyncio.run(self.judge.evaluate("Synthetic answer", "Trap", confirm_met=True))
        self.assertIs(result.meets_criteria, False)
        self.assertEqual(len(FakeOpenAI.instances), 3)
        self.assertTrue(all(client.closed for client in FakeOpenAI.instances))

    def test_invalid_json_and_non_boolean(self):
        for malformed in ["no JSON", '{"meets_criteria":"false"}', '{"reasoning":"missing verdict"}']:
            with self.subTest(malformed=malformed):
                FakeOpenAI.replies.append(malformed)
                with self.assertRaisesRegex(RuntimeError, "Invalid judge response"):
                    asyncio.run(self.judge.evaluate("Synthetic answer", "Criterion"))
                self.assertTrue(FakeOpenAI.instances[-1].closed)

    def test_client_closed_on_request_error(self):
        FakeOpenAI.replies.append(RuntimeError("Synthetic connection failure"))
        with self.assertRaisesRegex(RuntimeError, "Synthetic connection failure"):
            asyncio.run(self.judge.evaluate("Synthetic answer", "Criterion"))
        self.assertTrue(FakeOpenAI.instances[-1].closed)

    def test_unknown_provider_is_rejected(self):
        os.environ["HINDSIGHT_EVAL_JUDGE_PROVIDER"] = "typo"
        with self.assertRaisesRegex(RuntimeError, "Unsupported judge provider"):
            asyncio.run(self.judge.evaluate("Synthetic answer", "Criterion"))
        self.assertFalse(FakeOpenAI.instances)

    def test_openai_config_required(self):
        for key in ["HINDSIGHT_EVAL_JUDGE_BASE_URL", "HINDSIGHT_EVAL_JUDGE_API_KEY", "HINDSIGHT_EVAL_JUDGE_MODEL"]:
            with self.subTest(key=key):
                with patch.dict(os.environ, {key: ""}):
                    with self.assertRaisesRegex(RuntimeError, "needs"):
                        asyncio.run(self.judge.evaluate("Synthetic answer", "Criterion"))
        self.assertFalse(FakeOpenAI.instances)

    def test_google_route_and_model_prefix(self):
        async def generate_content(**kwargs):
            self.assertEqual(kwargs["model"], "gemini-test")
            self.assertEqual(kwargs["config"]["response_mime_type"], "application/json")
            return types.SimpleNamespace(text=verdict(True))

        fake_client = types.SimpleNamespace(
            aio=types.SimpleNamespace(models=types.SimpleNamespace(generate_content=generate_content))
        )
        for provider in ["gemini", "vertexai"]:
            with self.subTest(provider=provider):
                with patch.dict(os.environ, {
                    "HINDSIGHT_EVAL_JUDGE_PROVIDER": provider,
                    "HINDSIGHT_EVAL_JUDGE_MODEL": "google/gemini-test",
                }), patch.object(self.judge, "_client", return_value=fake_client):
                    result = asyncio.run(self.judge.evaluate("Synthetic answer", "Criterion"))
                    self.assertIs(result.meets_criteria, True)
        self.assertFalse(FakeOpenAI.instances)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--hindsight-root", type=Path, required=True)
    args = parser.parse_args()
    JudgeTests.judge = load_judge(args.hindsight_root.resolve())
    unittest.main(argv=[sys.argv[0]], verbosity=2)
