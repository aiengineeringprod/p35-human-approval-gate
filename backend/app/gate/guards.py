"""Guard checks shared by transitions. Each raises AppError with a stable code on violation."""
from __future__ import annotations

from datetime import datetime

from app.auth import Principal
from app.errors import AppError
from app.gate.record import ApprovalRecord
from app.gate.states import GateStatus
from app.risk.base import RiskTier


def require_source(record: ApprovalRecord, allowed: frozenset[GateStatus], action: str) -> None:
    if GateStatus(record.status) not in allowed:
        raise AppError(409, "INVALID_TRANSITION", f"Cannot {action} a request in status '{record.status}'.")


def ensure_not_requester(actor: Principal, record: ApprovalRecord, action: str) -> None:
    if actor.caller_id == record.requester_id:
        raise AppError(403, "SELF_APPROVAL_FORBIDDEN", f"The requester cannot {action} their own request.")


def requires_senior(record: ApprovalRecord) -> bool:
    return record.escalated or record.risk_tier == RiskTier.CRITICAL.value


def ensure_senior_if_required(actor: Principal, record: ApprovalRecord) -> None:
    if requires_senior(record) and actor.role != "senior_approver":
        raise AppError(403, "ESCALATION_REQUIRED", "This request needs a senior approver to decide.")


def is_expired(record: ApprovalRecord, now: datetime) -> bool:
    return record.expires_at is not None and now >= record.expires_at
