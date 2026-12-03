"""The transition table is the contract. Each transition module must agree with LEGAL_TRANSITIONS."""
from datetime import UTC, datetime

import pytest

from app.errors import AppError
from app.gate.record import ApprovalRecord
from app.gate.states import LEGAL_TRANSITIONS, OPEN_STATES, TERMINAL, GateStatus
from app.gate.transitions import approve, cancel, deny, escalate, execute, expire, revoke, submit
from app.risk.base import RiskTier
from tests.helpers import principal


def make(status: GateStatus, risk="medium", escalated=False, requester="agent-1") -> ApprovalRecord:
    now = datetime(2026, 1, 1, tzinfo=UTC)
    return ApprovalRecord(
        id="a1", tenant_id="t1", requester_id=requester, purpose="purpose text", action_type="transfer_funds",
        payload={"amount_cents": 1}, payload_hash="f" * 64, reference_payload=None, diff=[],
        risk_tier=risk, rule_codes=[], status=status.value, route="approval", idempotency_key="k" * 12,
        deadline_seconds=5, policy_version="v1", request_id="r" * 8, trace_id="0" * 32,
        created_at=now, updated_at=now, expires_at=datetime(2026, 1, 1, 0, 30, tzinfo=UTC), escalated=escalated,
    )


def test_terminal_states_have_no_outgoing_transitions():
    for state in TERMINAL:
        assert state not in LEGAL_TRANSITIONS


def test_every_transition_module_target_is_legal_from_its_sources():
    modules = {
        "approve": (approve.SOURCES, approve.TARGET),
        "deny": (deny.SOURCES, deny.TARGET),
        "cancel": (cancel.SOURCES, cancel.TARGET),
        "escalate": (escalate.SOURCES, escalate.TARGET),
        "expire": (expire.SOURCES, expire.TARGET),
    }
    for name, (sources, target) in modules.items():
        for source in sources:
            assert target in LEGAL_TRANSITIONS[source], name


def test_execute_and_revoke_sources_are_approved_only():
    assert execute.SOURCES == frozenset({GateStatus.APPROVED})
    assert revoke.SOURCES == frozenset({GateStatus.APPROVED})
    assert execute.OUTCOME_TARGET["executed"] == GateStatus.EXECUTED


def test_expire_covers_every_open_state():
    assert expire.SOURCES == OPEN_STATES


@pytest.mark.parametrize(
    ("amount_tier", "route", "status"),
    [("low", "auto", GateStatus.APPROVED), ("blocked", "blocked", GateStatus.BLOCKED),
     ("medium", "approval", GateStatus.PENDING_APPROVAL), ("critical", "approval", GateStatus.PENDING_APPROVAL)],
)
def test_submit_routes_by_tier(amount_tier, route, status):
    assert submit.route_for(RiskTier(amount_tier)) == (route, status)


def test_approve_rejects_executed_record():
    with pytest.raises(AppError) as info:
        approve.check(make(GateStatus.EXECUTED), principal("K-APPROVER-1"), now=datetime(2026, 1, 1, tzinfo=UTC),
                      reviewed_hash="f" * 64)
    assert info.value.code == "INVALID_TRANSITION"


def test_deny_rejects_approved_record():
    with pytest.raises(AppError) as info:
        deny.check(make(GateStatus.APPROVED), principal("K-APPROVER-1"))
    assert info.value.code == "INVALID_TRANSITION"


def test_escalate_only_from_pending():
    with pytest.raises(AppError):
        escalate.check(make(GateStatus.ESCALATED), principal("K-APPROVER-1"))
    escalate.check(make(GateStatus.PENDING_APPROVAL), principal("K-APPROVER-1"))


def test_cancel_allowed_while_escalated_but_not_after_approval():
    cancel.check(make(GateStatus.ESCALATED), principal("K-REQ-AGENT-1"))
    with pytest.raises(AppError):
        cancel.check(make(GateStatus.APPROVED), principal("K-REQ-AGENT-1"))


def test_cancel_by_someone_else_is_not_found():
    with pytest.raises(AppError) as info:
        cancel.check(make(GateStatus.PENDING_APPROVAL), principal("K-REQ-AGENT-2"))
    assert info.value.status_code == 404


def test_revoke_marks_approval_unusable():
    record = make(GateStatus.APPROVED)
    revoke.apply(record, "payload changed")
    assert record.status == "revoked" and record.error_code == "PAYLOAD_CHANGED_AFTER_APPROVAL"
