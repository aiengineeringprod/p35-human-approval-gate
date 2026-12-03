"""pending_approval -> escalated. Only a senior approver may decide an escalated request afterwards."""
from __future__ import annotations

from app.auth import Principal
from app.gate.guards import ensure_not_requester, require_source
from app.gate.record import ApprovalRecord
from app.gate.states import GateStatus

SOURCES = frozenset({GateStatus.PENDING_APPROVAL})
TARGET = GateStatus.ESCALATED


def check(record: ApprovalRecord, actor: Principal) -> None:
    require_source(record, SOURCES, "escalate")
    ensure_not_requester(actor, record, "escalate")


def apply(record: ApprovalRecord, reason: str) -> None:
    record.status = TARGET.value
    record.escalated = True
    record.decision_reason = reason
