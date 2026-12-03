"""Gate states and the legal transition table. The table is the single source of truth, tested in unit tests."""
from __future__ import annotations

from enum import StrEnum


class GateStatus(StrEnum):
    PENDING_APPROVAL = "pending_approval"
    ESCALATED = "escalated"
    APPROVED = "approved"
    DENIED = "denied"
    CANCELLED = "cancelled"
    EXPIRED = "expired"
    REVOKED = "revoked"
    EXECUTED = "executed"
    UNKNOWN_OUTCOME = "unknown_outcome"
    FAILED = "failed"
    BLOCKED = "blocked"


AWAITING_DECISION = frozenset({GateStatus.PENDING_APPROVAL, GateStatus.ESCALATED})
OPEN_STATES = frozenset({GateStatus.PENDING_APPROVAL, GateStatus.ESCALATED, GateStatus.APPROVED})
TERMINAL = frozenset(
    {
        GateStatus.DENIED,
        GateStatus.CANCELLED,
        GateStatus.EXPIRED,
        GateStatus.REVOKED,
        GateStatus.EXECUTED,
        GateStatus.UNKNOWN_OUTCOME,
        GateStatus.FAILED,
        GateStatus.BLOCKED,
    }
)

# Source state -> legal targets. Creation (submit) is handled separately in transitions/submit.py.
LEGAL_TRANSITIONS: dict[GateStatus, frozenset[GateStatus]] = {
    GateStatus.PENDING_APPROVAL: frozenset(
        {GateStatus.ESCALATED, GateStatus.APPROVED, GateStatus.DENIED, GateStatus.CANCELLED, GateStatus.EXPIRED}
    ),
    GateStatus.ESCALATED: frozenset(
        {GateStatus.APPROVED, GateStatus.DENIED, GateStatus.CANCELLED, GateStatus.EXPIRED}
    ),
    GateStatus.APPROVED: frozenset(
        {GateStatus.EXECUTED, GateStatus.UNKNOWN_OUTCOME, GateStatus.FAILED, GateStatus.EXPIRED, GateStatus.REVOKED}
    ),
}
