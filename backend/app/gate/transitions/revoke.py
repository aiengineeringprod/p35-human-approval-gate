"""approved -> revoked when the payload is changed after approval. The approval can never be used again."""
from __future__ import annotations

from app.gate.record import ApprovalRecord
from app.gate.states import GateStatus

SOURCES = frozenset({GateStatus.APPROVED})
TARGET = GateStatus.REVOKED


def apply(record: ApprovalRecord, reason: str) -> None:
    record.status = TARGET.value
    record.error_code = "PAYLOAD_CHANGED_AFTER_APPROVAL"
    record.decision_reason = reason
