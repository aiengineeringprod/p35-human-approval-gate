import pytest

from app.contracts import EmergencyStopChange
from app.errors import AppError
from app.executor import TransientExecutionError
from tests.helpers import body, build_gate, principal, transfer_body


async def approved(bundle):
    record, _ = await bundle.gate.submit(
        principal("K-REQ-AGENT-1"),
        transfer_body(),
        idempotency_key="stop-approved-001",
        request_id="request-stop-001",
        trace_id="0" * 32,
    )
    return await bundle.gate.approve(
        principal("K-APPROVER-1"),
        record.id,
        payload_hash_=record.payload_hash,
        reason=None,
    )


async def change(bundle, active, version):
    return await bundle.gate.change_emergency_stop(
        principal("K-SENIOR-1"),
        EmergencyStopChange(active=active, expected_version=version, reason="Incident containment decision"),
    )


async def test_stop_blocks_already_approved_action_without_consuming_binding_then_resume_executes():
    bundle = build_gate()
    record = await approved(bundle)
    await change(bundle, True, 0)
    with pytest.raises(AppError) as error:
        await bundle.gate.execute(principal("K-REQ-AGENT-1"), record.id, payload=record.payload, simulate="none")
    assert error.value.code == "EMERGENCY_STOP_ACTIVE"
    assert bundle.executor.calls == bundle.executor.side_effects == 0
    stored = await bundle.repo.get("t1", record.id)
    assert stored.status == "approved" and stored.approved_hash == record.approved_hash
    assert stored.expires_at == record.expires_at
    events = await bundle.repo.events("t1", record.id)
    assert events[-1].outcome == "blocked" and events[-1].detail["stop_version"] == 1
    await change(bundle, False, 1)
    done = await bundle.gate.execute(principal("K-REQ-AGENT-1"), record.id, payload=record.payload, simulate="none")
    assert done.status == "executed" and bundle.executor.side_effects == 1
    await change(bundle, True, 2)
    replay = await bundle.gate.execute(principal("K-REQ-AGENT-1"), record.id, payload=record.payload, simulate="none")
    assert replay.status == "executed" and bundle.executor.calls == 1


async def test_stop_is_rechecked_before_retry_after_pre_effect_failure():
    bundle = build_gate()
    record = await approved(bundle)

    async def fail_then_stop(**kwargs):
        bundle.executor.calls += 1
        await change(bundle, True, 0)
        raise TransientExecutionError("No side effect occurred")

    bundle.executor.perform = fail_then_stop
    with pytest.raises(AppError) as error:
        await bundle.gate.execute(principal("K-REQ-AGENT-1"), record.id, payload=record.payload, simulate="none")
    assert error.value.code == "EMERGENCY_STOP_ACTIVE"
    assert bundle.executor.calls == 1 and bundle.executor.side_effects == 0


async def test_stop_also_blocks_policy_auto_execution_and_does_not_affect_another_tenant():
    bundle = build_gate()
    await change(bundle, True, 0)
    with pytest.raises(AppError) as error:
        await bundle.gate.submit(
            principal("K-REQ-AGENT-1"),
            body("read_report", {"report": "weekly"}),
            idempotency_key="auto-stop-001",
            request_id="request-stop-001",
            trace_id="0" * 32,
        )
    assert error.value.code == "EMERGENCY_STOP_ACTIVE" and bundle.executor.calls == 0
    other, _ = await bundle.gate.submit(
        principal("K-OTHER-REQ"),
        body("read_report", {"report": "weekly"}),
        idempotency_key="auto-stop-001",
        request_id="request-stop-002",
        trace_id="0" * 32,
    )
    assert other.status == "executed"
    assert await bundle.repo.stop_events("t2") == []


@pytest.mark.parametrize("name", ["K-REQ-AGENT-1", "K-APPROVER-1", "K-AUDITOR-1"])
async def test_only_senior_can_change_stop_and_stale_resume_cannot_clear_it(name):
    bundle = build_gate()
    with pytest.raises(AppError) as error:
        await bundle.gate.change_emergency_stop(
            principal(name),
            EmergencyStopChange(active=True, reason="Incident containment", expected_version=0),
        )
    assert error.value.status_code == 403
    await change(bundle, True, 0)
    with pytest.raises(AppError) as stale:
        await change(bundle, False, 0)
    assert stale.value.code == "CONFLICT"
    assert (await bundle.repo.get_stop("t1")).active
    assert len(await bundle.repo.stop_events("t1")) == 1
