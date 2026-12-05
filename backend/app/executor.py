"""Action executor port. The fixture executor is a side-effect double that is idempotent by key.

`run_bounded` enforces the deadline and the retry budget. Only pre-effect failures are retried.
A timeout is an unknown outcome: the side effect may have happened, so it is never retried blindly.
"""
from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from typing import Literal

Simulation = Literal["none", "transient_once", "always_transient", "slow"]


class TransientExecutionError(Exception):
    """Raised before any side effect. Safe to retry within the budget."""


@dataclass(frozen=True)
class ExecutionOutcome:
    outcome: Literal["executed", "unknown_outcome", "failed"]
    attempts: int
    receipt_id: str | None
    error_code: str | None


class FixtureActionExecutor:
    def __init__(self) -> None:
        self._receipts: dict[str, str] = {}
        self.calls = 0

    @property
    def side_effects(self) -> int:
        return len(self._receipts)

    def receipt_for(self, idempotency_key: str) -> str | None:
        return self._receipts.get(idempotency_key)

    async def perform(self, *, idempotency_key: str, attempt: int, simulate: Simulation) -> str:
        self.calls += 1
        if simulate == "always_transient":
            raise TransientExecutionError("dependency returned 503 before the side effect")
        if simulate == "transient_once" and attempt == 1:
            raise TransientExecutionError("dependency returned 503 before the side effect")
        if simulate == "slow":
            await asyncio.sleep(3600)  # exceeds the deadline; cancelled by the caller
        # setdefault keeps the side effect once per key, even if the call is repeated.
        return self._receipts.setdefault(idempotency_key, f"rcpt-{len(self._receipts) + 1:06d}")


async def run_bounded(
    executor: FixtureActionExecutor,
    *,
    idempotency_key: str,
    simulate: Simulation,
    deadline_seconds: float,
    max_retries: int,
    backoff_seconds: float,
    before_attempt: Callable[[], Awaitable[None]] | None = None,
) -> ExecutionOutcome:
    attempt = 0
    try:
        async with asyncio.timeout(deadline_seconds):
            while True:
                if before_attempt is not None:
                    await before_attempt()
                attempt += 1
                try:
                    receipt = await executor.perform(
                        idempotency_key=idempotency_key, attempt=attempt, simulate=simulate
                    )
                    return ExecutionOutcome("executed", attempt, receipt, None)
                except TransientExecutionError:
                    if attempt > max_retries:
                        return ExecutionOutcome("failed", attempt, None, "EXECUTOR_UNAVAILABLE")
                    await asyncio.sleep(backoff_seconds * attempt)
    except TimeoutError:
        return ExecutionOutcome("unknown_outcome", max(attempt, 1), None, "DEPENDENCY_TIMEOUT")
