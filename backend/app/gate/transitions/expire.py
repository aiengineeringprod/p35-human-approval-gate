"""Any open state -> expired once the approval window has elapsed. Checked on every access and by sweep."""
from __future__ import annotations

from datetime import datetime

from app.gate.guards import is_expired
from app.gate.record import ApprovalRecord
from app.gate.states import OPEN_STATES, GateStatus

SOURCES = OPEN_STATES
TARGET = GateStatus.EXPIRED


def is_due(record: ApprovalRecord, now: datetime) -> bool:
    return GateStatus(record.status) in SOURCES and is_expired(record, now)


def apply(record: ApprovalRecord) -> None:
    record.status = TARGET.value
