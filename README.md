# Hindsight OpenAI Judge

Run official [Hindsight System Evals](https://github.com/hindsightai/hindsight/tree/main/hindsight-system-evals) with an independent OpenAI-compatible judge. No Gemini API key or Vertex AI account required.

This unofficial patch repository installs its own pinned upstream checkout, adds the judge backend, and runs existing Hindsight benchmarks without leaving this repository.

## Quick start

Prerequisites: Git, Python 3.11+, [uv](https://docs.astral.sh/uv/), a running Hindsight API server, and an independent judge API.

Clone this repository and enter its directory:

```sh
git clone https://github.com/rozsazoltan/hindsight-openai-judge.git
cd hindsight-openai-judge
```

From the repository root on Linux or macOS (Python 3.11+ must be available as `python3`):

```sh
./install.sh
```

On Windows (PowerShell):

```powershell
.\install.ps1
```

That's it for installation. The script fetches the tested Hindsight commit into `.upstream/hindsight`, applies the patch, runs `uv sync` and creates `.env` from the example. Existing configuration is preserved. No existing Hindsight checkout is modified.

Edit `.env` once with your judge endpoint, exact model ID and API key:

```dotenv
HINDSIGHT_EVAL_JUDGE_PROVIDER=openai
HINDSIGHT_EVAL_JUDGE_BASE_URL=http://127.0.0.1:8888/v1
HINDSIGHT_EVAL_JUDGE_MODEL=deepseek-v4.1-flash
HINDSIGHT_EVAL_JUDGE_API_KEY=replace-me
```

This example matches an Unsloth Studio gateway; use an actual model ID and key supported by your gateway. It must support OpenAI-compatible Chat Completions, temperature, Bearer authentication, and JSON-object responses. The file is ignored by Git.

### Benchmark

Start with the model you want to test configured in your Hindsight server.

```sh
./bench.sh run lfm-q8
```

Or in PowerShell:

```powershell
.\bench.ps1 run lfm-q8
```

Runs the independent judge preflight automatically, then the official minimum Retain suite. Results are saved to `results/lfm-q8.json`.

Switch the memory model in your Hindsight server, wait for readiness, and run again using the same judge:

```powershell
.\bench.ps1 run gpt-oss-20b
.\bench.ps1 compare lfm-q8 gpt-oss-20b
```

No directory changes or separate dependency/configuration commands. The installer does not launch a Hindsight server or install models; it installs the evaluation suite and connects to your existing server.

## More commands

```powershell
.\bench.ps1 smoke
.\bench.ps1 run lfm-q8-full --full
.\bench.ps1 run lfm-q8-reflect --suite reflect
.\bench.ps1 run lfm-q8-consolidation --suite consolidation
.\bench.ps1 run lfm-q8-debug --case "durable-among-noise" --fail-fast
.\bench.ps1 run my-model --api-url http://127.0.0.1:8890
.\bench.ps1 run lfm-q8-repeat --skip-smoke
```

Default server: `http://127.0.0.1:8890`; default suite: `retain`. Other supported suites: `recall`, `reflect`, `consolidation`, `refresh-pages`, `all`. Add `--full` for exhaustive cases. `--skip-smoke` is useful only after preflight is known to work. A result label cannot overwrite an existing report; choose a fresh label for retries.

On Linux and macOS, replace `.\bench.ps1` with `./bench.sh` in any example.
The installer accepts `--hindsight-root`, `--check-only` and `--skip-sync`.

```sh
./bench.sh smoke
./bench.sh run lfm-q8
./bench.sh compare lfm-q8 gpt-oss-20b
./install.sh --hindsight-root "$HOME/src/hindsight" --check-only
```

You can also run the Python scripts directly:

```sh
python3 scripts/install.py
python3 scripts/benchmark.py run lfm-q8
python3 scripts/benchmark.py compare lfm-q8 gpt-oss-20b
```

## How it works

```text
This repository
  ├─ Hindsight API (127.0.0.1:8890)
  │    └─ Unsloth Studio → local model under test
  └─ Judge (127.0.0.1:8888/v1)
       └─ OpenAI-compatible gateway → independent model
```

The two roles must resolve to different models. A gateway URL can serve both roles if it routes by model ID. Check gateway logs to verify actual routing.

The judge settings in this repository's `.env` are separate from Hindsight's server settings. The launcher clears stale inherited `HINDSIGHT_EVAL_JUDGE_*` environment variables before passing the local env file to uv. The judge may be remote even when the gateway URL is local.

The patch changes two upstream files:

- `hindsight-system-evals/hindsight_system_evals/judge.py`: adds explicit OpenAI-compatible routing, retains Gemini and Vertex AI, validates JSON verdict booleans, and creates/closes each OpenAI async client on the same event loop.
- `hindsight-system-evals/pyproject.toml`: declares the OpenAI SDK dependency. `uv sync` may update the upstream lockfile.

The original criteria, confirmation count, temperature settings and majority-vote code remain unchanged. The patch also raises on invalid JSON instead of coercing invalid values into incorrect verdicts, including for Google backends. Upstream confirmation calls can still ignore individual judge exceptions; inspect logs for infrastructure errors.

## Reproducibility

The managed checkout is pinned to [f96517530ee95852d5a47dcee320c6f61d1c493a](https://github.com/hindsightai/hindsight/commit/f96517530ee95852d5a47dcee320c6f61d1c493a). The patch matches source blobs `b97f7d926556f1fb4b93698ab352e5a8b239defd` (judge) and `d497924265343cfb80622d6e4a2b907c4752ef5c` (project metadata). Installation does not silently follow upstream main or reset an existing checkout.

Use the same Hindsight server version, judge, evaluation settings and test inputs for each model. Check pytest totals, recorded JSON item counts, and trap counts: infrastructure failures may not appear in reports, and trap counts are separate from correctness. Record model names, quantizations and runtime settings manually if remote metadata is unknown. Judge preflight tests functionality, not model quality or provider routing. Results are not necessarily comparable to official leaderboards with a different judge.

Use a disposable Hindsight evaluation instance/database when possible; the upstream suite creates and deletes test banks.

## Existing checkout (optional)

You can still apply the patch to an existing, compatible Git checkout instead of the managed one:

```powershell
.\install.ps1 -HindsightRoot "D:\github\test\hindsight" -CheckOnly
.\install.ps1 -HindsightRoot "D:\github\test\hindsight"
.\bench.ps1 --hindsight-root "D:\github\test\hindsight" run lfm-q8
```

The installer checks patch compatibility, detects an already-applied patch and stops on conflicts. It does not force changes. Custom checkouts are not guaranteed to match the pinned commit. If you have hand-edited the judge already, use the default managed checkout instead.

For manual patch installation, apply `patches/hindsight-openai-judge.patch` from the upstream root using `git apply --check <patch>` followed by `git apply <patch>`, then run `uv sync` inside `hindsight-system-evals`. To remove the patch, use `git apply --reverse --check <patch>` and `git apply --reverse <patch>` from the upstream root if the check succeeds; review the lockfile separately. Do not reset unrelated changes.

## Offline tests

After installation:

```powershell
python .\tests\test_patch.py --hindsight-root .\.upstream\hindsight
python .\tests\test_workflow.py
```

These tests verify patch routing, client lifetime, configuration, and the installer/launcher workflow using fake SDKs, a temporary local Git repository and mocked subprocess calls. They do not measure real model quality.

## Troubleshooting

- **405 Method Not Allowed / Server: unsloth-studio**: Hindsight API URL is actually the inference gateway. Set `--api-url` to Hindsight.
- **A VertexAI judge needs a service-account key file and project id**: the original backend is active, or the intended judge settings were not loaded.
- **Event loop is closed / Cannot send a request, as the client has been closed.**: verify the patch is installed; the OpenAI client must not be cached.
- **401/404/400**: verify judge key, endpoint, exact model ID and JSON/temperature support.
- **Invalid judge response**: fix the judge before collecting scores.
- **Patch does not match your checkout**: stop. Use the default pinned installation, not a force patch.
- **Preflight passed but evaluation failed**: distinguish assertion/quality failures from infrastructure errors before interpreting scores.

## License and attribution

This project is licensed under the [GNU Affero General Public License](LICENSE),
version 3 or any later version at your option (`AGPL-3.0-or-later`).

The patch modifies [Hindsight](https://github.com/hindsightai/hindsight).
The [upstream MIT license and copyright notice](LICENSE.hindsight) apply to the original Hindsight code.
No affiliation or endorsement is implied.

Benchmark inputs and extracted facts are sent to the configured independent judge. A local gateway may forward them to a remote service. Review data handling before using private material. Never publish API keys, real memory contents or private benchmark logs.
