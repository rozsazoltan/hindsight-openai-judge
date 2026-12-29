"""Live judge-only preflight; run from the patched evals environment."""

import asyncio
import os

from hindsight_system_evals.judge import evaluate, judge_model


async def check(criterion: str, expected: bool, *, confirm_met: bool = False) -> None:
    result = await evaluate("Paris is in France.", criterion, confirm_met=confirm_met)
    if result.meets_criteria is not expected:
        raise RuntimeError(f"Unexpected judge verdict: {result!r}")
    print(result, flush=True)


def main() -> None:
    if os.getenv("HINDSIGHT_EVAL_JUDGE_PROVIDER") != "openai":
        raise RuntimeError("Set HINDSIGHT_EVAL_JUDGE_PROVIDER=openai before this preflight.")
    print(f"Judge: {judge_model()}", flush=True)
    # Independent loops reproduce pytest's function-scoped lifecycle.
    asyncio.run(check("The answer states Paris is in France.", True))
    asyncio.run(check("The answer states Paris is in Germany.", False))
    asyncio.run(check("The answer states Paris is in France.", True, confirm_met=True))
    print("Judge preflight passed. No Hindsight memory bank was accessed.")


if __name__ == "__main__":
    main()
