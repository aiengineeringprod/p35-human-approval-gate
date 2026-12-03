"""awaiting decision -> cancelled, by the requester who created the request."""
from __future__ import annotations

from app.auth import Principal
from app.errors import AppError
from app.gate.guards import require_source
from app.gate.record import ApprovalRecord
from app.gate.states import AWAITING_DECISION, GateStatus

SOURCES = AWAITING_DECISION
TARGET = GateStatus.CANCELLED


def check(record: ApprovalRecord, actor: Principal) -> None:
    require_source(record, SOURCES, "cancel")
    if actor.caller_id != record.requester_id:
        raise AppError(404, "NOT_FOUND", "Approval request not found.")


def apply(record: ApprovalRecord) -> None:
    record.status = TARGET.value
