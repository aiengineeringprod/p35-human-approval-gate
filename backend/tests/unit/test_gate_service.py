"""Gate behaviour end to end at the service layer, using the in-memory repository and a fake clock."""
from datetime import timedelta

import pytest

from app.errors import AppError
from app.gate.record import ApprovalRecord
from app.gate.repository import MemoryApprovalRepository
from tests.helpers import TRANSFER, body, build_gate, principal, transfer_body

REQ = "K-REQ-AGENT-1"
APP = "K-APPROVER-1"
APP2 = "K-APPROVER-2"
SEN = "K-SENIOR-1"


async def submit(b, key="idem-key-0001", **kw):
    record, replayed = await b.gate.submit(principal(REQ), kw.get("body") or transfer_body(), idempotency_key=key,
                                           request_id="rid-00000001", trace_id="0" * 32)
    return record


async def test_low_risk_action_is_auto_approved_and_executed(clock):
    b = build_gate(clock)
    record = await b.gate.submit(principal(REQ), body("read_report", {"report": "w"}),
                                 idempotency_key="idem-low-0001", request_id="r" * 8, trace_id="0" * 32)
    rec = record[0]
    assert rec.status == "executed" and rec.route == "auto" and rec.approver_id == "policy:risk-engine"
    assert b.executor.side_effects == 1


async def test_medium_risk_waits_and_is_bound_to_reviewed_hash(clock):
    b = build_gate(clock)
    rec = await submit(b, body=transfer_body(150000))
    assert rec.status == "pending_approval" and rec.route == "approval"
    assert b.executor.side_effects == 0
    rec = await b.gate.approve(principal(APP), rec.id, payload_hash_=rec.payload_hash, reason="matches invoice")
    assert rec.status == "approved" and rec.approved_hash == rec.payload_hash
    rec = await b.gate.execute(principal(REQ), rec.id, payload=dict(TRANSFER, amount_cents=150000), simulate="none")
    assert rec.status == "executed" and b.executor.side_effects == 1


async def test_changed_payload_after_approval_revokes_it(clock):
    b = build_gate(clock)
    rec = await submit(b)
    await b.gate.approve(principal(APP), rec.id, payload_hash_=rec.payload_hash, reason=None)
    with pytest.raises(AppError) as info:
        await b.gate.execute(principal(REQ), rec.id, payload=dict(TRANSFER, amount_cents=999), simulate="none")
    assert info.value.code == "PAYLOAD_CHANGED_AFTER_APPROVAL"
    stored = await b.repo.get("t1", rec.id)
    assert stored.status == "revoked"
    assert b.executor.side_effects == 0
    # The original payload no longer works either: the approval is gone, not re-bound.
    with pytest.raises(AppError) as again:
        await b.gate.execute(principal(REQ), rec.id, payload=TRANSFER, simulate="none")
    assert again.value.code == "INVALID_TRANSITION"


async def test_reviewer_with_stale_hash_cannot_approve(clock):
    b = build_gate(clock)
    rec = await submit(b)
    with pytest.raises(AppError) as info:
        await b.gate.approve(principal(APP), rec.id, payload_hash_="0" * 64, reason=None)
    assert info.value.code == "PAYLOAD_HASH_MISMATCH"
    assert (await b.repo.get("t1", rec.id)).status == "pending_approval"


async def test_requester_cannot_approve_their_own_request_when_holding_approver_key(clock):
    b = build_gate(clock)
    alice_req = principal("K-ALICE-REQ")
    alice_app = principal("K-ALICE-APP")
    rec, _ = await b.gate.submit(alice_req, transfer_body(), idempotency_key="idem-alice-01",
                                 request_id="rid-00000002", trace_id="0" * 32)
    with pytest.raises(AppError) as info:
        await b.gate.approve(alice_app, rec.id, payload_hash_=rec.payload_hash, reason=None)
    assert info.value.status_code == 403 and info.value.code == "SELF_APPROVAL_FORBIDDEN"
    with pytest.raises(AppError) as deny:
        await b.gate.deny(alice_app, rec.id, reason="self deny attempt")
    assert deny.value.code == "SELF_APPROVAL_FORBIDDEN"
    with pytest.raises(AppError) as esc:
        await b.gate.escalate(alice_app, rec.id, reason="self escalate attempt")
    assert esc.value.code == "SELF_APPROVAL_FORBIDDEN"


async def test_approval_expires_and_cannot_be_used(clock):
    b = build_gate(clock)
    rec = await submit(b, body=transfer_body(250000))  # HIGH: 600 seconds
    clock.advance(601)
    with pytest.raises(AppError) as info:
        await b.gate.approve(principal(APP), rec.id, payload_hash_=rec.payload_hash, reason=None)
    assert info.value.code == "APPROVAL_EXPIRED"
    assert (await b.repo.get("t1", rec.id)).status == "expired"


async def test_approved_request_expires_before_execution(clock):
    b = build_gate(clock)
    rec = await submit(b, body=transfer_body(250000))
    await b.gate.approve(principal(APP), rec.id, payload_hash_=rec.payload_hash, reason=None)
    clock.advance(600)  # exactly the deadline
    with pytest.raises(AppError) as info:
        await b.gate.execute(principal(REQ), rec.id, payload=dict(TRANSFER, amount_cents=250000), simulate="none")
    assert info.value.code == "APPROVAL_EXPIRED"
    assert b.executor.side_effects == 0


async def test_sweep_expires_only_overdue_open_requests(clock):
    b = build_gate(clock)
    overdue = await submit(b, key="idem-sweep-01", body=transfer_body(250000))
    fresh = await submit(b, key="idem-sweep-02", body=transfer_body(260000))
    clock.advance(601)
    fresh.expires_at = clock.now + timedelta(hours=1)
    await b.repo.save(fresh, fresh.version)
    expired = await b.gate.sweep_expired(principal(APP))
    assert expired == [overdue.id]
    assert (await b.repo.get("t1", fresh.id)).status == "pending_approval"


async def test_escalation_moves_decision_to_senior(clock):
    b = build_gate(clock)
    rec = await submit(b, body=transfer_body(200000))
    esc = await b.gate.escalate(principal(APP), rec.id, reason="needs senior sign-off today")
    assert esc.status == "escalated" and esc.escalated
    with pytest.raises(AppError) as info:
        await b.gate.approve(principal(APP2), rec.id, payload_hash_=rec.payload_hash, reason=None)
    assert info.value.code == "ESCALATION_REQUIRED"
    approved = await b.gate.approve(principal(SEN), rec.id, payload_hash_=rec.payload_hash, reason="ok")
    assert approved.status == "approved" and approved.approver_id == "senior-1"


async def test_critical_tier_needs_senior_without_escalation(clock):
    b = build_gate(clock)
    rec = await submit(b, key="idem-crit-001", body=body("delete_records", {"table": "t", "scope": "all"}))
    assert rec.risk_tier == "critical"
    with pytest.raises(AppError) as info:
        await b.gate.approve(principal(APP), rec.id, payload_hash_=rec.payload_hash, reason=None)
    assert info.value.code == "ESCALATION_REQUIRED"


async def test_only_requester_can_cancel_and_only_while_awaiting(clock):
    b = build_gate(clock)
    rec = await submit(b)
    with pytest.raises(AppError) as other:
        await b.gate.cancel(principal("K-REQ-AGENT-2"), rec.id)
    assert other.value.status_code == 404
    cancelled = await b.gate.cancel(principal(REQ), rec.id)
    assert cancelled.status == "cancelled"
    with pytest.raises(AppError) as again:
        await b.gate.cancel(principal(REQ), rec.id)
    assert again.value.code == "INVALID_TRANSITION"


async def test_idempotent_replay_returns_same_record_and_conflict_on_different_payload(clock):
    b = build_gate(clock)
    first = await submit(b, key="idem-replay-1")
    replay, was_replayed = await b.gate.submit(principal(REQ), transfer_body(), idempotency_key="idem-replay-1",
                                               request_id="rid-00000009", trace_id="0" * 32)
    assert was_replayed and replay.id == first.id
    with pytest.raises(AppError) as info:
        await b.gate.submit(principal(REQ), transfer_body(999), idempotency_key="idem-replay-1",
                            request_id="rid-00000010", trace_id="0" * 32)
    assert info.value.code == "IDEMPOTENCY_CONFLICT"


async def test_execute_replay_does_not_repeat_the_side_effect(clock):
    b = build_gate(clock)
    rec = await submit(b, body=transfer_body(250000))
    await b.gate.approve(principal(APP), rec.id, payload_hash_=rec.payload_hash, reason=None)
    payload = dict(TRANSFER, amount_cents=250000)
    await b.gate.execute(principal(REQ), rec.id, payload=payload, simulate="none")
    again = await b.gate.execute(principal(REQ), rec.id, payload=payload, simulate="none")
    assert again.status == "executed" and b.executor.side_effects == 1


async def test_transient_failure_is_retried_within_the_budget(clock):
    b = build_gate(clock, max_executor_retries=2)
    rec = await submit(b, body=transfer_body(250000))
    await b.gate.approve(principal(APP), rec.id, payload_hash_=rec.payload_hash, reason=None)
    done = await b.gate.execute(principal(REQ), rec.id, payload=dict(TRANSFER, amount_cents=250000),
                                simulate="transient_once")
    assert done.status == "executed" and done.execution_attempts == 2


async def test_retry_budget_exhaustion_fails_without_side_effect(clock):
    b = build_gate(clock, max_executor_retries=1)
    rec = await submit(b, body=transfer_body(250000))
    await b.gate.approve(principal(APP), rec.id, payload_hash_=rec.payload_hash, reason=None)
    done = await b.gate.execute(principal(REQ), rec.id, payload=dict(TRANSFER, amount_cents=250000),
                                simulate="always_transient")
    assert done.status == "failed" and done.execution_attempts == 2 and b.executor.side_effects == 0


async def test_timeout_yields_unknown_outcome_and_blocks_blind_retry(clock):
    b = build_gate(clock)
    rec = await submit(b, body=transfer_body(250000))
    await b.gate.approve(principal(APP), rec.id, payload_hash_=rec.payload_hash, reason=None)
    rec_row = await b.repo.get("t1", rec.id)
    rec_row.deadline_seconds = 0.05
    await b.repo.save(rec_row, rec_row.version)
    done = await b.gate.execute(principal(REQ), rec.id, payload=dict(TRANSFER, amount_cents=250000),
                                simulate="slow")
    assert done.status == "unknown_outcome" and done.error_code == "DEPENDENCY_TIMEOUT"
    with pytest.raises(AppError) as info:
        await b.gate.execute(principal(REQ), rec.id, payload=dict(TRANSFER, amount_cents=250000), simulate="none")
    assert info.value.code == "UNKNOWN_REMOTE_OUTCOME"


async def test_fault_injection_can_be_disabled(clock):
    b = build_gate(clock, fixture_faults_enabled=False)
    rec = await submit(b, body=transfer_body(250000))
    await b.gate.approve(principal(APP), rec.id, payload_hash_=rec.payload_hash, reason=None)
    with pytest.raises(AppError) as info:
        await b.gate.execute(principal(REQ), rec.id, payload=dict(TRANSFER, amount_cents=250000),
                             simulate="transient_once")
    assert info.value.code == "FAULT_INJECTION_DISABLED"


async def test_blocked_action_is_never_queued(clock):
    b = build_gate(clock)
    rec = await submit(b, key="idem-block-01", body=body("format_disk", {"device": "sda"}))
    assert rec.status == "blocked" and rec.route == "blocked" and "UNKNOWN_ACTION_TYPE" in rec.rule_codes
    with pytest.raises(AppError):
        await b.gate.approve(principal(APP), rec.id, payload_hash_=rec.payload_hash, reason=None)


async def test_audit_trail_never_contains_payload_values(clock):
    b = build_gate(clock)
    rec = await submit(b, body=transfer_body(250000))
    await b.gate.approve(principal(APP), rec.id, payload_hash_=rec.payload_hash, reason="ok")
    events = await b.repo.events("t1", rec.id)
    assert [e.step for e in events] == ["submit", "approve"]
    assert "acct-7781" not in str(events) and "250000" not in str(events)
    assert all(e.detail.get("payload_hash") == rec.payload_hash for e in events)


async def test_stale_version_write_is_a_conflict():
    repo = MemoryApprovalRepository()
    from datetime import UTC, datetime
    now = datetime(2026, 1, 1, tzinfo=UTC)
    record = ApprovalRecord(
        id="x", tenant_id="t1", requester_id="a", purpose="purpose text", action_type="read_report", payload={},
        payload_hash="0" * 64, reference_payload=None, diff=[], risk_tier="low", rule_codes=[], status="approved",
        route="auto", idempotency_key="idem-cas-0001", deadline_seconds=5, policy_version="v1",
        request_id="rid-cas-0001", trace_id="0" * 32, created_at=now, updated_at=now,
    )
    await repo.add(record)
    fresh = await repo.get("t1", "x")
    fresh.status = "executed"
    fresh.version = 2
    await repo.save(fresh, 1)
    with pytest.raises(AppError) as info:
        await repo.save(record, 1)  # stale copy still says version 1
    assert info.value.code == "CONFLICT"


async def test_repository_never_leaks_across_tenants(clock):
    b = build_gate(clock)
    rec = await submit(b)
    assert await b.repo.get("t2", rec.id) is None
    assert await b.repo.get_by_idempotency("t2", rec.idempotency_key) is None
