"""Approval gate routes. Every route authenticates, checks role, then calls the gate service."""
from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, Header, Query, Request, Response

from app.agent.proposer import propose_action
from app.auth import Principal, require_role
from app.contracts import (
    ActionIn,
    ActionView,
    DecisionIn,
    EmergencyStopChange,
    EmergencyStopEvent,
    EmergencyStopView,
    EventView,
    ExecuteIn,
    ProposalIn,
    ProposalView,
    ReasonIn,
    SweepView,
)
from app.deps import current_principal, get_gate
from app.errors import AppError
from app.gate.record import ApprovalRecord, AuditEvent
from app.gate.service import ApprovalGate
from app.telemetry import tracer

router = APIRouter(prefix="/api/v1", tags=["Approval gate"])
ERROR_RESPONSES = {
    401: {"description": "UNAUTHENTICATED: missing or unknown X-API-Key."},
    403: {"description": "FORBIDDEN, SELF_APPROVAL_FORBIDDEN or ESCALATION_REQUIRED."},
    404: {"description": "NOT_FOUND: the request does not exist or is outside your tenant or scope."},
    409: {"description": "Conflict: INVALID_TRANSITION, APPROVAL_EXPIRED, PAYLOAD_HASH_MISMATCH, "
          "PAYLOAD_CHANGED_AFTER_APPROVAL, IDEMPOTENCY_CONFLICT, UNKNOWN_REMOTE_OUTCOME, "
          "EMERGENCY_STOP_ACTIVE or CONFLICT."},
    422: {"description": "VALIDATION_ERROR or PROPOSAL_INVALID."},
}


def current_trace_id() -> str:
    span_context = tracer().start_span("trace-id").get_span_context()
    return f"{span_context.trace_id:032x}" if span_context.trace_id else uuid.uuid4().hex


def to_view(record: ApprovalRecord) -> ActionView:
    return ActionView(**{name: getattr(record, name) for name in ActionView.model_fields})


def to_event(event: AuditEvent) -> EventView:
    return EventView(**{name: getattr(event, name) for name in EventView.model_fields})


@router.get("/emergency-stop", response_model=EmergencyStopView, responses=ERROR_RESPONSES,
            summary="Inspect this tenant's durable execution stop")
async def emergency_stop(
    gate: ApprovalGate = Depends(get_gate), principal: Principal = Depends(current_principal),
) -> EmergencyStopView:
    return await gate.emergency_stop(principal)


@router.put(
    "/emergency-stop", response_model=EmergencyStopView, responses=ERROR_RESPONSES,
    summary="Activate or explicitly resume execution (senior approver only)",
    description="Tenant-scoped, durable and audited. Send the inspected expected_version; stale writes conflict. "
    "Every automatic/manual executor attempt and retry rechecks the stop immediately before dispatch. "
    "Already admitted calls are not cancelled; approvals retain their original hash and expiry.",
)
async def change_emergency_stop(
    body: EmergencyStopChange, gate: ApprovalGate = Depends(get_gate),
    principal: Principal = Depends(current_principal),
) -> EmergencyStopView:
    return await gate.change_emergency_stop(principal, body)


@router.get("/emergency-stop/events", response_model=list[EmergencyStopEvent], responses=ERROR_RESPONSES,
            summary="Read the newest 100 tenant-scoped stop/resume audit records")
async def emergency_stop_events(
    gate: ApprovalGate = Depends(get_gate), principal: Principal = Depends(current_principal),
) -> list[EmergencyStopEvent]:
    return await gate.repo.stop_events(principal.tenant_id)


@router.post(
    "/proposals",
    response_model=ProposalView,
    summary="Ask the agent for a schema-validated action proposal",
    description="Runs the proposer. The output is validated against ActionProposal and is NOT submitted. "
    "Submit it with POST /actions to start the gate.",
    responses=ERROR_RESPONSES,
)
async def propose(
    body: ProposalIn, request: Request, principal: Principal = Depends(current_principal)
) -> ProposalView:
    require_role(principal, "requester")
    proposal = await propose_action(request.app.state.provider, body.task)
    return ProposalView(**proposal.model_dump(), source=request.app.state.provider.name)


@router.post(
    "/actions",
    status_code=201,
    response_model=ActionView,
    summary="Submit an agent action for risk classification and gating",
    description="Classifies the action. LOW is auto-approved and executed. MEDIUM, HIGH and CRITICAL wait "
    "for a human. BLOCKED is denied. Requires an Idempotency-Key header; a replay returns 200 with "
    "Idempotent-Replayed: true.",
    responses={**ERROR_RESPONSES, 400: {"description": "IDEMPOTENCY_KEY_REQUIRED."}},
)
async def submit_action(
    body: ActionIn,
    request: Request,
    response: Response,
    gate: ApprovalGate = Depends(get_gate),
    principal: Principal = Depends(current_principal),
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
) -> ActionView:
    if not idempotency_key or not 8 <= len(idempotency_key) <= 128:
        raise AppError(400, "IDEMPOTENCY_KEY_REQUIRED", "Send an Idempotency-Key header of 8 to 128 characters.")
    record, replayed = await gate.submit(
        principal, body, idempotency_key=idempotency_key,
        request_id=request.state.request_id, trace_id=current_trace_id(),
    )
    if replayed:
        response.status_code = 200
        response.headers["Idempotent-Replayed"] = "true"
    return to_view(record)


@router.get(
    "/actions",
    response_model=list[ActionView],
    summary="List approval requests visible to the caller",
    description=(
        "Requesters see their own requests. Approvers and auditors see the whole tenant. "
        "Use status=pending_approval,escalated,approved to list open work regardless of age."
    ),
    responses=ERROR_RESPONSES,
)
async def list_actions(
    status: str | None = Query(default=None, description="Comma-separated statuses, e.g. pending_approval,escalated."),
    limit: int = Query(default=100, ge=1, le=200, description="Newest first."),
    gate: ApprovalGate = Depends(get_gate),
    principal: Principal = Depends(current_principal),
) -> list[ActionView]:
    statuses = [s.strip() for s in status.split(",") if s.strip()] if status else None
    return [to_view(r) for r in await gate.list(principal, statuses, limit=limit)]


@router.get(
    "/actions/{approval_id}",
    response_model=ActionView,
    summary="Get one approval request",
    responses=ERROR_RESPONSES,
)
async def get_action(
    approval_id: str, gate: ApprovalGate = Depends(get_gate), principal: Principal = Depends(current_principal)
) -> ActionView:
    return to_view(await gate.get(principal, approval_id))


@router.get(
    "/actions/{approval_id}/events",
    response_model=list[EventView],
    summary="Audit trail for one approval request",
    description="Records step, actor, outcome and policy version. Payloads are never copied into the trail.",
    responses=ERROR_RESPONSES,
)
async def action_events(
    approval_id: str, gate: ApprovalGate = Depends(get_gate), principal: Principal = Depends(current_principal)
) -> list[EventView]:
    return [to_event(e) for e in await gate.events(principal, approval_id)]


@router.post(
    "/actions/sweep-expired",
    response_model=SweepView,
    summary="Expire every open request whose approval window has elapsed",
    responses=ERROR_RESPONSES,
)
async def sweep_expired(
    gate: ApprovalGate = Depends(get_gate), principal: Principal = Depends(current_principal)
) -> SweepView:
    ids = await gate.sweep_expired(principal)
    return SweepView(expired=len(ids), approval_ids=ids)


@router.post(
    "/actions/{approval_id}/approve",
    response_model=ActionView,
    summary="Approve a request bound to the reviewed payload hash",
    description="The reviewer must send the payload_hash they inspected. A different payload, an expired "
    "window, a self-approval or a missing senior role are each rejected with a distinct code.",
    responses=ERROR_RESPONSES,
)
async def approve(
    approval_id: str,
    body: DecisionIn,
    gate: ApprovalGate = Depends(get_gate),
    principal: Principal = Depends(current_principal),
) -> ActionView:
    record = await gate.approve(principal, approval_id, payload_hash_=body.payload_hash, reason=body.reason)
    return to_view(record)


@router.post(
    "/actions/{approval_id}/deny",
    response_model=ActionView,
    summary="Deny a pending request",
    responses=ERROR_RESPONSES,
)
async def deny(
    approval_id: str,
    body: ReasonIn,
    gate: ApprovalGate = Depends(get_gate),
    principal: Principal = Depends(current_principal),
) -> ActionView:
    return to_view(await gate.deny(principal, approval_id, reason=body.reason))


@router.post(
    "/actions/{approval_id}/escalate",
    response_model=ActionView,
    summary="Escalate a pending request to a senior approver",
    description="After escalation only a senior_approver may approve or deny.",
    responses=ERROR_RESPONSES,
)
async def escalate(
    approval_id: str,
    body: ReasonIn,
    gate: ApprovalGate = Depends(get_gate),
    principal: Principal = Depends(current_principal),
) -> ActionView:
    return to_view(await gate.escalate(principal, approval_id, reason=body.reason))


@router.post(
    "/actions/{approval_id}/cancel",
    response_model=ActionView,
    summary="Withdraw a pending request (requester only)",
    responses=ERROR_RESPONSES,
)
async def cancel(
    approval_id: str, gate: ApprovalGate = Depends(get_gate), principal: Principal = Depends(current_principal)
) -> ActionView:
    return to_view(await gate.cancel(principal, approval_id))


@router.post(
    "/actions/{approval_id}/execute",
    response_model=ActionView,
    summary="Execute an approved request with the exact approved payload",
    description="Re-hashes the payload. A changed payload revokes the approval (409). A failed execution "
    "returns 502 after the bounded retry budget; a timeout returns 504 with an unknown outcome and is never "
    "retried blindly. Every attempt rechecks the tenant emergency stop (409 EMERGENCY_STOP_ACTIVE); "
    "a stop does not consume or rebind the approval.",
    responses={**ERROR_RESPONSES, 403: {"description": "FORBIDDEN or FAULT_INJECTION_DISABLED."},
               502: {"description": "EXECUTOR_UNAVAILABLE after the retry budget."},
               504: {"description": "Unknown remote outcome: DEPENDENCY_TIMEOUT."}},
)
async def execute(
    approval_id: str,
    body: ExecuteIn,
    gate: ApprovalGate = Depends(get_gate),
    principal: Principal = Depends(current_principal),
) -> ActionView:
    record = await gate.execute(principal, approval_id, payload=body.payload, simulate=body.simulate)
    if record.status == "failed":
        raise AppError(
            502, "EXECUTOR_UNAVAILABLE", "Retry budget exhausted before any side effect. The approval is consumed."
        )
    if record.status == "unknown_outcome":
        raise AppError(
            504, "DEPENDENCY_TIMEOUT", "The executor timed out. The remote outcome is unknown; reconcile by key."
        )
    return to_view(record)
