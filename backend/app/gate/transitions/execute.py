"""approved -> executed | unknown_outcome | failed. Execution is allowed only for the exact approved payload."""
from __future__ import annotations

from datetime import datetime

from app.canonical import payload_hash
from app.executor import ExecutionOutcome
from app.gate.guards import require_source
from app.gate.record import ApprovalRecord
from app.gate.states import GateStatus

SOURCES = frozenset({GateStatus.APPROVED})
OUTCOME_TARGET = {
    "executed": GateStatus.EXECUTED,
    "unknown_outcome": GateStatus.UNKNOWN_OUTCOME,
    "failed": GateStatus.FAILED,
}


def payload_matches(record: ApprovalRecord, payload: dict) -> bool:
    return payload_hash(record.action_type, payload) == record.approved_hash


def check(record: ApprovalRecord, payload: dict) -> bool:
    """Returns True when the payload matches. The caller revokes the approval when it does not."""
    require_source(record, SOURCES, "execute")
    return payload_matches(record, payload)


def apply(record: ApprovalRecord, outcome: ExecutionOutcome, *, now: datetime) -> None:
    record.status = OUTCOME_TARGET[outcome.outcome].value
    record.execution_attempts = outcome.attempts
    record.execution_outcome = outcome.outcome
    record.error_code = outcome.error_code
    record.executed_at = now

