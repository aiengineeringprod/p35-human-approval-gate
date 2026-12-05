"""Repository port plus the in-memory adapter used by unit and contract tests.

Every method takes tenant_id, so cross-tenant reads are impossible by construction.
"""
from __future__ import annotations

import copy
from collections.abc import Iterable
from datetime import datetime
from typing import Protocol

from app.contracts import EmergencyStopChange, EmergencyStopEvent, EmergencyStopView
from app.errors import AppError
from app.gate.record import ApprovalRecord, AuditEvent


class ApprovalRepository(Protocol):
    async def get_stop(self, tenant_id: str) -> EmergencyStopView: ...
    async def set_stop(
        self, tenant_id: str, change: EmergencyStopChange, actor: str, now: datetime
    ) -> EmergencyStopView: ...
    async def stop_events(self, tenant_id: str) -> list[EmergencyStopEvent]: ...
    async def add(self, record: ApprovalRecord) -> None: ...
    async def get(self, tenant_id: str, approval_id: str) -> ApprovalRecord | None: ...
    async def get_by_idempotency(self, tenant_id: str, key: str) -> ApprovalRecord | None: ...
    async def save(self, record: ApprovalRecord, expected_version: int) -> None: ...
    async def list(
        self, tenant_id: str, *, caller_id: str | None, statuses: Iterable[str] | None, limit: int = 100
    ) -> list[ApprovalRecord]: ...
    async def append_event(self, event: AuditEvent) -> None: ...
    async def events(self, tenant_id: str, approval_id: str) -> list[AuditEvent]: ...
    async def ping(self) -> bool: ...


class MemoryApprovalRepository:
    """Copies on read and write, like a database, so callers cannot mutate stored state by accident."""

    def __init__(self) -> None:
        self._stops: dict[str, EmergencyStopView] = {}
        self._stop_events: list[EmergencyStopEvent] = []
        self._records: dict[str, ApprovalRecord] = {}
        self._events: list[AuditEvent] = []
        self._next_event_id = 1

    async def add(self, record: ApprovalRecord) -> None:
        for existing in self._records.values():
            if existing.tenant_id == record.tenant_id and existing.idempotency_key == record.idempotency_key:
                raise AppError(409, "IDEMPOTENCY_CONFLICT", "Idempotency key already used.")
        self._records[record.id] = copy.deepcopy(record)

    async def get(self, tenant_id: str, approval_id: str) -> ApprovalRecord | None:
        record = self._records.get(approval_id)
        if record is None or record.tenant_id != tenant_id:
            return None
        return copy.deepcopy(record)

    async def get_by_idempotency(self, tenant_id: str, key: str) -> ApprovalRecord | None:
        for record in self._records.values():
            if record.tenant_id == tenant_id and record.idempotency_key == key:
                return copy.deepcopy(record)
        return None

    async def save(self, record: ApprovalRecord, expected_version: int) -> None:
        stored = self._records.get(record.id)
        if stored is None or stored.version != expected_version:
            raise AppError(409, "CONFLICT", "The request was changed concurrently. Reload and try again.")
        self._records[record.id] = copy.deepcopy(record)

    async def list(
        self, tenant_id: str, *, caller_id: str | None, statuses: Iterable[str] | None, limit: int = 100
    ) -> list[ApprovalRecord]:
        wanted = set(statuses) if statuses is not None else None
        rows = [
            copy.deepcopy(r)
            for r in self._records.values()
            if r.tenant_id == tenant_id
            and (caller_id is None or r.requester_id == caller_id)
            and (wanted is None or r.status in wanted)
        ]
        return sorted(rows, key=lambda r: r.created_at, reverse=True)[:limit]

    async def append_event(self, event: AuditEvent) -> None:
        event.id = self._next_event_id
        self._next_event_id += 1
        self._events.append(copy.deepcopy(event))

    async def events(self, tenant_id: str, approval_id: str) -> list[AuditEvent]:
        return [copy.deepcopy(e) for e in self._events if e.tenant_id == tenant_id and e.approval_id == approval_id]

    async def ping(self) -> bool:
        return True

    async def get_stop(self, tenant_id: str) -> EmergencyStopView:
        return copy.deepcopy(self._stops.get(tenant_id, EmergencyStopView(tenant_id=tenant_id)))

    async def set_stop(
        self, tenant_id: str, change: EmergencyStopChange, actor: str, now: datetime
    ) -> EmergencyStopView:
        current = self._stops.get(tenant_id, EmergencyStopView(tenant_id=tenant_id))
        if current.version != change.expected_version:
            raise AppError(409, "CONFLICT", "Emergency stop changed concurrently. Reload before changing it.")
        state = EmergencyStopView(
            tenant_id=tenant_id, active=change.active, version=current.version + 1,
            reason=change.reason, changed_by=actor, updated_at=now,
        )
        event = EmergencyStopEvent(id=len(self._stop_events) + 1, **state.model_dump())
        self._stops[tenant_id] = copy.deepcopy(state)
        self._stop_events.append(event)
        return state

    async def stop_events(self, tenant_id: str) -> list[EmergencyStopEvent]:
        return copy.deepcopy([event for event in reversed(self._stop_events) if event.tenant_id == tenant_id][:100])
