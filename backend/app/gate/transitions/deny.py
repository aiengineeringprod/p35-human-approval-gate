"""pending_approval | escalated -> denied. Terminal: the requester must submit a new request."""
from __future__ import annotations

from datetime import datetime

from app.auth import Principal
from app.gate.guards import ensure_not_requester, ensure_senior_if_required, require_source
from app.gate.record import ApprovalRecord
from app.gate.states import AWAITING_DECISION, GateStatus

SOURCES = AWAITING_DECISION
TARGET = GateStatus.DENIED


def check(record: ApprovalRecord, actor: Principal) -> None:
    require_source(record, SOURCES, "deny")
    ensure_not_requester(actor, record, "deny")
    ensure_senior_if_required(actor, record)


def apply(record: ApprovalRecord, actor: Principal, *, now: datetime, reason: str) -> None:
    record.status = TARGET.value
    record.approver_id = actor.caller_id
    record.decided_at = now
    record.decision_reason = reason
