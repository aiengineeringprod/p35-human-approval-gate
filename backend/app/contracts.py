"""Versioned API contracts (v1). Every request model forbids unknown fields.

Model output is never trusted: proposals are validated against ActionProposal before use, and the
gate re-validates everything again on submission.
"""
from __future__ import annotations

import json
from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.executor import Simulation

MAX_PAYLOAD_BYTES = 8192
ACTION_TYPE_PATTERN = r"^[a-z][a-z_]{2,39}$"
HASH_PATTERN = r"^[a-f0-9]{64}$"


def _check_payload_size(value: dict[str, Any]) -> dict[str, Any]:
    size = len(json.dumps(value, ensure_ascii=False).encode("utf-8"))
    if size > MAX_PAYLOAD_BYTES:
        raise ValueError(f"payload exceeds {MAX_PAYLOAD_BYTES} bytes")
    return value


class ActionIn(BaseModel):
    """An action an agent wants to perform. Tenant and caller come from the API key, not this body."""

    model_config = ConfigDict(extra="forbid", json_schema_extra={
        "examples": [{
            "purpose": "Pay approved vendor invoice 4411",
            "action_type": "transfer_funds",
            "payload": {"amount_cents": 150000, "currency": "USD", "to_account": "acct-7781"},
            "reference_payload": {"amount_cents": 150000, "currency": "USD", "to_account": "acct-7781"},
            "deadline_seconds": 5,
        }],
    })

    purpose: str = Field(min_length=5, max_length=200, description="Why the agent wants this action.")
    action_type: str = Field(pattern=ACTION_TYPE_PATTERN, description="Catalog action, for example transfer_funds.")
    payload: dict[str, Any] = Field(description="Exact action arguments. The approval binds to their hash.")
    reference_payload: dict[str, Any] | None = Field(
        default=None, description="Optional previously reviewed payload, used to show a reviewer the diff."
    )
    deadline_seconds: float | None = Field(default=None, gt=0, le=60)

    @field_validator("payload", "reference_payload")
    @classmethod
    def _size(cls, value: dict[str, Any] | None) -> dict[str, Any] | None:
        return _check_payload_size(value) if value is not None else value


class ProposalIn(BaseModel):
    model_config = ConfigDict(extra="forbid", json_schema_extra={
        "examples": [{"task": "Transfer 1500 dollars to vendor account 7781 for invoice 4411"}],
    })
    task: str = Field(min_length=5, max_length=1000, description="Natural-language task for the agent.")


class ActionProposal(BaseModel):
    """Schema the model must satisfy. Risk tier and approval state are not fields, so output cannot set them."""

    model_config = ConfigDict(extra="forbid")
    action_type: str = Field(pattern=ACTION_TYPE_PATTERN)
    purpose: str = Field(min_length=5, max_length=200)
    payload: dict[str, Any]
    rationale: str = Field(max_length=300)

    @field_validator("payload")
    @classmethod
    def _size(cls, value: dict[str, Any]) -> dict[str, Any]:
        return _check_payload_size(value)


class ProposalView(ActionProposal):
    source: Literal["fixture", "azure"]


class DecisionIn(BaseModel):
    model_config = ConfigDict(extra="forbid", json_schema_extra={
        "examples": [{"payload_hash": "9f2c" * 16, "reason": "Amount and beneficiary match the invoice."}],
    })
    payload_hash: str = Field(
        pattern=HASH_PATTERN, description="The payload_hash the reviewer inspected. Must match exactly."
    )
    reason: str | None = Field(default=None, max_length=300)


class ReasonIn(BaseModel):
    model_config = ConfigDict(extra="forbid", json_schema_extra={
        "examples": [{"reason": "Needs a senior sign-off: amount is above the high-risk threshold."}],
    })
    reason: str = Field(min_length=5, max_length=300)


class ExecuteIn(BaseModel):
    model_config = ConfigDict(extra="forbid", json_schema_extra={
        "examples": [{"payload": {"amount_cents": 150000, "currency": "USD", "to_account": "acct-7781"},
                      "simulate": "none"}],
    })
    payload: dict[str, Any] = Field(description="The payload the agent is about to execute.")
    simulate: Simulation = Field(
        default="none", description="Fault injection for the fixture executor (needs FIXTURE_FAULTS_ENABLED)."
    )

    @field_validator("payload")
    @classmethod
    def _size(cls, value: dict[str, Any]) -> dict[str, Any]:
        return _check_payload_size(value)


class ActionView(BaseModel):
    id: str
    tenant_id: str
    requester_id: str
    purpose: str
    action_type: str
    payload: dict[str, Any]
    payload_hash: str
    diff: list[dict[str, Any]]
    risk_tier: str
    rule_codes: list[str]
    route: str
    status: str
    approver_id: str | None
    approved_hash: str | None
    decision_reason: str | None
    escalated: bool
    expires_at: datetime | None
    decided_at: datetime | None
    executed_at: datetime | None
    execution_attempts: int
    execution_outcome: str | None
    error_code: str | None
    deadline_seconds: float
    policy_version: str
    request_id: str
    trace_id: str
    version: int
    created_at: datetime
    updated_at: datetime


class EventView(BaseModel):
    id: int
    step: str
    action: str
    actor: str
    outcome: str
    policy_version: str
    detail: dict[str, Any]
    created_at: datetime


class SweepView(BaseModel):
    expired: int
    approval_ids: list[str]


class SessionView(BaseModel):
    tenant_id: str
    caller_id: str
    role: str
    provider: Literal["fixture", "azure"]
    policy_version: str
    fault_injection: bool
    catalog: dict[str, str]
    rules: list[dict[str, str]]
    ttl_seconds: dict[str, int]


class ErrorDetail(BaseModel):
    code: str
    message: str


class ErrorEnvelope(BaseModel):
    error: ErrorDetail
    request_id: str


class EmergencyStopChange(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    active: bool = Field(strict=True, description="True blocks new execution attempts in this tenant.")
    reason: str = Field(min_length=5, max_length=300)
    expected_version: int = Field(ge=0, strict=True, description="Version last inspected; stale writes conflict.")


class EmergencyStopView(BaseModel):
    tenant_id: str
    active: bool = False
    version: int = 0
    reason: str | None = None
    changed_by: str | None = None
    updated_at: datetime | None = None


class EmergencyStopEvent(BaseModel):
    id: int
    tenant_id: str
    active: bool
    version: int
    reason: str
    changed_by: str
    updated_at: datetime
