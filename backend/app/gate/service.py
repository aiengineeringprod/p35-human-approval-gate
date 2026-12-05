"""ApprovalGate: the only place that combines classification, transitions, persistence and execution.

Order of checks in every decision: role, existence and tenant scope, self-approval, senior requirement,
expiry, payload binding. Authorization is enforced here, not in the HTTP layer.
"""
from __future__ import annotations

from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from uuid import uuid4

from app.auth import Principal, require_role
from app.canonical import payload_hash
from app.config import Settings
from app.contracts import EmergencyStopChange, EmergencyStopView
from app.diff import diff_payloads
from app.errors import AppError
from app.executor import FixtureActionExecutor, Simulation, run_bounded
from app.gate.record import ApprovalRecord, AuditEvent
from app.gate.repository import ApprovalRepository
from app.gate.states import OPEN_STATES, GateStatus
from app.gate.transitions import approve, cancel, deny, escalate, execute, expire, revoke, submit
from app.risk.base import ActionInput
from app.risk.engine import evaluate, ttl_seconds
from app.telemetry import EXECUTION_OUTCOMES, EXECUTION_RETRIES, GATE_TRANSITIONS, POLICY_DENIALS, tracer

POLICY_ACTOR = "policy:risk-engine"


def utcnow() -> datetime:
    return datetime.now(UTC)


class ApprovalGate:
    def __init__(
        self,
        *,
        repo: ApprovalRepository,
        executor: FixtureActionExecutor,
        settings: Settings,
        clock: Callable[[], datetime] = utcnow,
    ) -> None:
        self.repo = repo
        self.executor = executor
        self.settings = settings
        self.clock = clock

    async def emergency_stop(self, actor: Principal) -> EmergencyStopView:
        return await self.repo.get_stop(actor.tenant_id)

    async def change_emergency_stop(self, actor: Principal, change: EmergencyStopChange) -> EmergencyStopView:
        require_role(actor, "senior_approver")
        return await self.repo.set_stop(actor.tenant_id, change, actor.caller_id, self.clock())

    # ----- reads -------------------------------------------------------------------------------
    async def get(self, actor: Principal, approval_id: str) -> ApprovalRecord:
        record = await self.repo.get(actor.tenant_id, approval_id)
        if record is None or (actor.role == "requester" and record.requester_id != actor.caller_id):
            raise AppError(404, "NOT_FOUND", "Approval request not found.")
        return record

    async def list(
        self, actor: Principal, statuses: list[str] | None, limit: int = 100
    ) -> list[ApprovalRecord]:
        caller = actor.caller_id if actor.role == "requester" else None
        return await self.repo.list(actor.tenant_id, caller_id=caller, statuses=statuses, limit=limit)

    async def events(self, actor: Principal, approval_id: str):
        await self.get(actor, approval_id)
        return await self.repo.events(actor.tenant_id, approval_id)

    # ----- creation ----------------------------------------------------------------------------
    async def submit(
        self, actor: Principal, body, *, idempotency_key: str, request_id: str, trace_id: str
    ) -> tuple[ApprovalRecord, bool]:
        require_role(actor, "requester")
        digest = payload_hash(body.action_type, body.payload)
        existing = await self.repo.get_by_idempotency(actor.tenant_id, idempotency_key)
        if existing is not None:
            if existing.payload_hash != digest or existing.requester_id != actor.caller_id:
                raise AppError(409, "IDEMPOTENCY_CONFLICT", "This key was used for a different request.")
            return existing, True

        with tracer().start_as_current_span("gate.classify"):
            decision = evaluate(ActionInput(body.action_type, body.payload), self.settings.policy_version)
        route, status = submit.route_for(decision.tier)
        now = self.clock()
        ttl = ttl_seconds(decision.tier, self.settings) if route == "approval" else None
        record = ApprovalRecord(
            id=str(uuid4()),
            tenant_id=actor.tenant_id,
            requester_id=actor.caller_id,
            purpose=body.purpose,
            action_type=body.action_type,
            payload=body.payload,
            payload_hash=digest,
            reference_payload=body.reference_payload,
            diff=diff_payloads(body.reference_payload, body.payload) if body.reference_payload is not None else [],
            risk_tier=decision.tier.value,
            rule_codes=list(decision.rule_codes),
            status=status.value,
            route=route,
            idempotency_key=idempotency_key,
            deadline_seconds=body.deadline_seconds or self.settings.default_deadline_seconds,
            policy_version=self.settings.policy_version,
            request_id=request_id,
            trace_id=trace_id,
            created_at=now,
            updated_at=now,
            expires_at=now + timedelta(seconds=ttl) if ttl else None,
        )
        if route == "auto":
            record.approver_id = POLICY_ACTOR
            record.approved_hash = digest
            record.decided_at = now
        if route == "blocked":
            for code in decision.rule_codes or ("UNKNOWN_ACTION_TYPE",):
                POLICY_DENIALS.labels(rule=code).inc()
        await self.repo.add(record)
        GATE_TRANSITIONS.labels(step="submit", outcome=status.value).inc()
        await self._audit(
            record, step="submit", action="submit", actor=actor.caller_id, outcome=status.value,
            detail={"risk_tier": record.risk_tier, "rule_codes": record.rule_codes, "route": route},
        )
        if route == "auto":
            await self._execute(record, body.payload, simulate="none", actor=POLICY_ACTOR)
        return record, False

    # ----- decisions ---------------------------------------------------------------------------
    async def approve(self, actor: Principal, approval_id: str, *, payload_hash_: str, reason: str | None):
        require_role(actor, "approver", "senior_approver")
        record = await self.get(actor, approval_id)
        expected = record.version
        if await self._expire_if_due(record, actor.caller_id):
            raise AppError(409, "APPROVAL_EXPIRED", "The approval window has elapsed. Submit the action again.")
        approve.check(record, actor, now=self.clock(), reviewed_hash=payload_hash_)
        approve.apply(record, actor, now=self.clock(), reason=reason)
        await self._save(record, expected, step="approve", actor=actor.caller_id, outcome=record.status)
        return record

    async def deny(self, actor: Principal, approval_id: str, *, reason: str):
        require_role(actor, "approver", "senior_approver")
        record = await self.get(actor, approval_id)
        expected = record.version
        deny.check(record, actor)
        deny.apply(record, actor, now=self.clock(), reason=reason)
        await self._save(record, expected, step="deny", actor=actor.caller_id, outcome=record.status)
        return record

    async def escalate(self, actor: Principal, approval_id: str, *, reason: str):
        require_role(actor, "approver")
        record = await self.get(actor, approval_id)
        expected = record.version
        if await self._expire_if_due(record, actor.caller_id):
            raise AppError(409, "APPROVAL_EXPIRED", "The approval window has elapsed. Submit the action again.")
        escalate.check(record, actor)
        escalate.apply(record, reason)
        await self._save(record, expected, step="escalate", actor=actor.caller_id, outcome=record.status)
        return record

    async def cancel(self, actor: Principal, approval_id: str):
        require_role(actor, "requester")
        record = await self.get(actor, approval_id)
        expected = record.version
        cancel.check(record, actor)
        cancel.apply(record)
        await self._save(record, expected, step="cancel", actor=actor.caller_id, outcome=record.status)
        return record

    async def execute(
        self, actor: Principal, approval_id: str, *, payload: dict, simulate: Simulation
    ) -> ApprovalRecord:
        require_role(actor, "requester")
        record = await self.get(actor, approval_id)
        if record.status == GateStatus.EXECUTED.value:
            return record  # idempotent replay: the side effect already happened exactly once
        if record.status == GateStatus.UNKNOWN_OUTCOME.value:
            raise AppError(
                409, "UNKNOWN_REMOTE_OUTCOME",
                "A previous execution has an unknown outcome. Reconcile by idempotency key; do not retry blindly.",
            )
        if simulate != "none" and not self.settings.fixture_faults_enabled:
            raise AppError(403, "FAULT_INJECTION_DISABLED", "Fault injection is disabled in this environment.")
        if await self._expire_if_due(record, actor.caller_id):
            raise AppError(409, "APPROVAL_EXPIRED", "The approval window has elapsed. Submit the action again.")
        expected = record.version
        if not execute.check(record, payload):
            # The payload changed after approval. The approval is invalidated, not silently re-bound.
            revoke.apply(record, reason="Payload differs from the approved payload hash.")
            await self._save(record, expected, step="execute", actor=actor.caller_id, outcome="revoked")
            raise AppError(
                409, "PAYLOAD_CHANGED_AFTER_APPROVAL",
                "The payload differs from the approved payload. The approval was revoked; submit a new request.",
            )
        await self._execute(record, payload, simulate=simulate, actor=actor.caller_id)
        return record

    async def sweep_expired(self, actor: Principal) -> list[str]:
        require_role(actor, "approver", "senior_approver")
        now = self.clock()
        expired: list[str] = []
        for record in await self.repo.list(actor.tenant_id, caller_id=None, statuses=OPEN_STATES):
            if expire.is_due(record, now):
                expected = record.version
                expire.apply(record)
                await self._save(record, expected, step="expire", actor=POLICY_ACTOR, outcome=record.status)
                expired.append(record.id)
        return expired

    # ----- internals ---------------------------------------------------------------------------
    async def _expire_if_due(self, record: ApprovalRecord, actor_label: str) -> bool:
        if not expire.is_due(record, self.clock()):
            return False
        expected = record.version
        expire.apply(record)
        await self._save(record, expected, step="expire", actor=actor_label, outcome=record.status)
        return True

    async def _execute(self, record: ApprovalRecord, payload: dict, *, simulate: Simulation, actor: str) -> None:
        async def check_stop() -> None:
            state = await self.repo.get_stop(record.tenant_id)
            if state.active:
                POLICY_DENIALS.labels(rule="EMERGENCY_STOP").inc()
                await self._audit(
                    record, step="emergency_stop", action="execute", actor=actor, outcome="blocked",
                    detail={"stop_version": state.version},
                )
                raise AppError(
                    409, "EMERGENCY_STOP_ACTIVE",
                    "Tenant execution is stopped. A senior approver must explicitly resume it.",
                )

        with tracer().start_as_current_span("gate.execute") as span:
            span.set_attribute("p35.approval_id", record.id)
            outcome = await run_bounded(
                self.executor,
                idempotency_key=record.id,
                simulate=simulate,
                deadline_seconds=record.deadline_seconds,
                max_retries=self.settings.max_executor_retries,
                backoff_seconds=self.settings.executor_backoff_seconds,
                before_attempt=check_stop,
            )
        if outcome.attempts > 1:
            EXECUTION_RETRIES.inc(outcome.attempts - 1)
        EXECUTION_OUTCOMES.labels(outcome=outcome.outcome).inc()
        expected = record.version
        execute.apply(record, outcome, now=self.clock())
        record.error_code = outcome.error_code
        await self._save(record, expected, step="execute", actor=actor, outcome=outcome.outcome)
        await self._audit(
            record, step="execute", action="execute", actor=actor, outcome=outcome.outcome,
            detail={"attempts": outcome.attempts, "error_code": outcome.error_code,
                    "receipt_id": outcome.receipt_id, "simulate": simulate},
        )

    async def _save(self, record: ApprovalRecord, expected: int, *, step: str, actor: str, outcome: str) -> None:
        record.version = expected + 1
        record.updated_at = self.clock()
        await self.repo.save(record, expected)
        GATE_TRANSITIONS.labels(step=step, outcome=outcome).inc()
        await self._audit(record, step=step, action=step, actor=actor, outcome=outcome, detail={})

    async def _audit(
        self, record: ApprovalRecord, *, step: str, action: str, actor: str, outcome: str, detail: dict
    ) -> None:
        # Payloads are deliberately not copied into the audit trail (data minimisation).
        await self.repo.append_event(
            AuditEvent(
                approval_id=record.id,
                tenant_id=record.tenant_id,
                step=step,
                action=action,
                actor=actor,
                outcome=outcome,
                policy_version=record.policy_version,
                trace_id=record.trace_id,
                detail={"payload_hash": record.payload_hash, **detail},
                created_at=self.clock(),
            )
        )

