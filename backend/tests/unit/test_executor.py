import pytest

from app.executor import FixtureActionExecutor, run_bounded


async def run(executor, simulate="none", deadline=1.0, retries=2, key="key-1"):
    return await run_bounded(
        executor, idempotency_key=key, simulate=simulate, deadline_seconds=deadline,
        max_retries=retries, backoff_seconds=0.0,
    )


async def test_clean_execution_succeeds_on_first_attempt():
    executor = FixtureActionExecutor()
    outcome = await run(executor)
    assert outcome.outcome == "executed" and outcome.attempts == 1 and outcome.receipt_id


async def test_one_transient_failure_is_retried_within_budget():
    outcome = await run(FixtureActionExecutor(), simulate="transient_once")
    assert outcome.outcome == "executed" and outcome.attempts == 2


async def test_retry_budget_is_bounded():
    outcome = await run(FixtureActionExecutor(), simulate="always_transient", retries=2)
    assert outcome.outcome == "failed"
    assert outcome.attempts == 3  # 1 try + 2 retries, then stop
    assert outcome.error_code == "EXECUTOR_UNAVAILABLE"


async def test_timeout_is_unknown_outcome_and_is_never_retried():
    executor = FixtureActionExecutor()
    outcome = await run(executor, simulate="slow", deadline=0.05)
    assert outcome.outcome == "unknown_outcome"
    assert outcome.attempts == 1
    assert executor.calls == 1
    assert executor.side_effects == 0


async def test_side_effect_happens_once_per_idempotency_key():
    executor = FixtureActionExecutor()
    first = await executor.perform(idempotency_key="same", attempt=1, simulate="none")
    second = await executor.perform(idempotency_key="same", attempt=1, simulate="none")
    assert first == second and executor.side_effects == 1


@pytest.mark.parametrize("retries", [0, 1])
async def test_zero_retries_fails_on_first_transient(retries):
    outcome = await run(FixtureActionExecutor(), simulate="transient_once", retries=retries)
    if retries == 0:
        assert outcome.outcome == "failed" and outcome.attempts == 1
    else:
        assert outcome.outcome == "executed" and outcome.attempts == 2
