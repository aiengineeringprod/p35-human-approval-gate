"""pending_approval | escalated -> approved. The approval binds to the payload hash the reviewer saw."""
from __future__ import annotations

from datetime import datetime

from app.auth import Principal
from app.errors import AppError
from app.gate.guards import ensure_not_requester, ensure_senior_if_required, is_expired, require_source
from app.gate.record import ApprovalRecord
from app.gate.states import AWAITING_DECISION, GateStatus

SOURCES = AWAITING_DECISION
TARGET = GateStatus.APPROVED


def check(record: ApprovalRecord, actor: Principal, *, now: datetime, reviewed_hash: str) -> None:
    require_source(record, SOURCES, "approve")
    ensure_not_requester(actor, record, "approve")
    ensure_senior_if_required(actor, record)
    if is_expired(record, now):
        raise AppError(409, "APPROVAL_EXPIRED", "The approval window has elapsed. Submit the action again.")
    if reviewed_hash != record.payload_hash:
        raise AppError(
            409,
            "PAYLOAD_HASH_MISMATCH",
            "The reviewed payload hash does not match this request. Reload and review again.",
        )


def apply(record: ApprovalRecord, actor: Principal, *, now: datetime, reason: str | None) -> None:
    record.status = TARGET.value
    record.approver_id = actor.caller_id
    record.approved_hash = record.payload_hash
    record.decided_at = now
    record.decision_reason = reason
