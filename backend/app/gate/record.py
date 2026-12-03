from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Any


@dataclass
class ApprovalRecord:
    id: str
    tenant_id: str
    requester_id: str
    purpose: str
    action_type: str
    payload: dict[str, Any]
    payload_hash: str
    reference_payload: dict[str, Any] | None
    diff: list[dict[str, Any]]
    risk_tier: str
    rule_codes: list[str]
    status: str
    route: str  # auto | approval | blocked
    idempotency_key: str
    deadline_seconds: float
    policy_version: str
    request_id: str
    trace_id: str
    created_at: datetime
    updated_at: datetime
    version: int = 1
    approver_id: str | None = None
    approved_hash: str | None = None
    decision_reason: str | None = None
    escalated: bool = False
    expires_at: datetime | None = None
    decided_at: datetime | None = None
    executed_at: datetime | None = None
    execution_attempts: int = 0
    execution_outcome: str | None = None
    error_code: str | None = None


@dataclass
class AuditEvent:
    approval_id: str
    tenant_id: str
    step: str
    action: str
    actor: str
    outcome: str
    policy_version: str
    trace_id: str
    detail: dict[str, Any]
    created_at: datetime
    id: int | None = None
