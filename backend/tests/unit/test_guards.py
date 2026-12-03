from datetime import UTC, datetime, timedelta

import pytest

from app.errors import AppError
from app.gate.guards import ensure_not_requester, ensure_senior_if_required, is_expired, requires_senior
from app.gate.record import ApprovalRecord
from tests.helpers import principal


def record(requester="alice", risk="medium", escalated=False, expires=None) -> ApprovalRecord:
    now = datetime(2026, 1, 1, tzinfo=UTC)
    return ApprovalRecord(
        id="a", tenant_id="t1", requester_id=requester, purpose="purpose text", action_type="send_email",
        payload={}, payload_hash="0" * 64, reference_payload=None, diff=[], risk_tier=risk, rule_codes=[],
        status="pending_approval", route="approval", idempotency_key="idem-key-1234", deadline_seconds=5,
        policy_version="v1", request_id="rid-12345678", trace_id="0" * 32, created_at=now, updated_at=now,
        escalated=escalated, expires_at=expires,
    )


def test_same_caller_in_any_role_is_the_requester():
    with pytest.raises(AppError) as info:
        ensure_not_requester(principal("K-ALICE-APP"), record(requester="alice"), "approve")
    assert info.value.status_code == 403 and info.value.code == "SELF_APPROVAL_FORBIDDEN"


def test_different_caller_passes_self_check():
    ensure_not_requester(principal("K-APPROVER-1"), record(requester="alice"), "approve")


def test_critical_and_escalated_need_senior():
    assert requires_senior(record(risk="critical"))
    assert requires_senior(record(escalated=True))
    assert not requires_senior(record(risk="high"))


def test_approver_cannot_decide_critical_but_senior_can():
    with pytest.raises(AppError) as info:
        ensure_senior_if_required(principal("K-APPROVER-1"), record(risk="critical"))
    assert info.value.code == "ESCALATION_REQUIRED"
    ensure_senior_if_required(principal("K-SENIOR-1"), record(risk="critical"))


def test_expiry_boundary_is_inclusive():
    expires = datetime(2026, 1, 1, 12, 5, tzinfo=UTC)
    rec = record(expires=expires)
    assert not is_expired(rec, expires - timedelta(seconds=1))
    assert is_expired(rec, expires)  # exactly at the deadline counts as expired


def test_no_expiry_never_expires():
    assert not is_expired(record(expires=None), datetime(2100, 1, 1, tzinfo=UTC))
