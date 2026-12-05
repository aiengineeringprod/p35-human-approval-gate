"""PostgreSQL adapter. Optimistic concurrency: UPDATE ... WHERE version = expected, or 409 CONFLICT."""
from __future__ import annotations

from collections.abc import Iterable
from datetime import datetime
from typing import Any

from sqlalchemy import and_, insert, select, text, update
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncEngine

from app.contracts import EmergencyStopChange, EmergencyStopEvent, EmergencyStopView
from app.errors import AppError
from app.gate.record import ApprovalRecord, AuditEvent
from app.models import approval_requests, audit_events, emergency_stop_events, emergency_stops

RECORD_COLUMNS = [c.name for c in approval_requests.columns]


def _to_record(row: Any) -> ApprovalRecord:
    data = {name: row._mapping[name] for name in RECORD_COLUMNS}
    return ApprovalRecord(**data)


def _record_values(record: ApprovalRecord) -> dict[str, Any]:
    return {name: getattr(record, name) for name in RECORD_COLUMNS if name != "id"}


class SqlApprovalRepository:
    def __init__(self, engine: AsyncEngine) -> None:
        self._engine = engine

    async def add(self, record: ApprovalRecord) -> None:
        try:
            async with self._engine.begin() as conn:
                await conn.execute(insert(approval_requests).values(**_record_values(record), id=record.id))
        except IntegrityError as exc:
            raise AppError(409, "IDEMPOTENCY_CONFLICT", "Idempotency key already used.") from exc

    async def get(self, tenant_id: str, approval_id: str) -> ApprovalRecord | None:
        async with self._engine.connect() as conn:
            row = (
                await conn.execute(
                    select(approval_requests).where(
                        and_(approval_requests.c.id == approval_id, approval_requests.c.tenant_id == tenant_id)
                    )
                )
            ).first()
        return _to_record(row) if row else None

    async def get_by_idempotency(self, tenant_id: str, key: str) -> ApprovalRecord | None:
        async with self._engine.connect() as conn:
            row = (
                await conn.execute(
                    select(approval_requests).where(
                        and_(approval_requests.c.tenant_id == tenant_id, approval_requests.c.idempotency_key == key)
                    )
                )
            ).first()
        return _to_record(row) if row else None

    async def save(self, record: ApprovalRecord, expected_version: int) -> None:
        async with self._engine.begin() as conn:
            result = await conn.execute(
                update(approval_requests)
                .where(
                    and_(
                        approval_requests.c.id == record.id,
                        approval_requests.c.tenant_id == record.tenant_id,
                        approval_requests.c.version == expected_version,
                    )
                )
                .values(**_record_values(record))
            )
        if result.rowcount != 1:
            raise AppError(409, "CONFLICT", "The request was changed concurrently. Reload and try again.")

    async def list(
        self, tenant_id: str, *, caller_id: str | None, statuses: Iterable[str] | None, limit: int = 100
    ) -> list[ApprovalRecord]:
        query = select(approval_requests).where(approval_requests.c.tenant_id == tenant_id)
        if caller_id is not None:
            query = query.where(approval_requests.c.requester_id == caller_id)
        if statuses is not None:
            query = query.where(approval_requests.c.status.in_(list(statuses)))
        query = query.order_by(approval_requests.c.created_at.desc()).limit(limit)
        async with self._engine.connect() as conn:
            rows = (await conn.execute(query)).all()
        return [_to_record(row) for row in rows]

    async def append_event(self, event: AuditEvent) -> None:
        async with self._engine.begin() as conn:
            await conn.execute(
                insert(audit_events).values(
                    approval_id=event.approval_id,
                    tenant_id=event.tenant_id,
                    step=event.step,
                    action=event.action,
                    actor=event.actor,
                    outcome=event.outcome,
                    policy_version=event.policy_version,
                    trace_id=event.trace_id,
                    detail=event.detail,
                    created_at=event.created_at,
                )
            )

    async def events(self, tenant_id: str, approval_id: str) -> list[AuditEvent]:
        query = (
            select(audit_events)
            .where(and_(audit_events.c.approval_id == approval_id, audit_events.c.tenant_id == tenant_id))
            .order_by(audit_events.c.id)
        )
        async with self._engine.connect() as conn:
            rows = (await conn.execute(query)).all()
        return [
            AuditEvent(
                id=row.id,
                approval_id=row.approval_id,
                tenant_id=row.tenant_id,
                step=row.step,
                action=row.action,
                actor=row.actor,
                outcome=row.outcome,
                policy_version=row.policy_version,
                trace_id=row.trace_id,
                detail=row.detail,
                created_at=row.created_at,
            )
            for row in rows
        ]

    async def ping(self) -> bool:
        async with self._engine.connect() as conn:
            await conn.execute(text("SELECT 1"))
        return True

    async def get_stop(self, tenant_id: str) -> EmergencyStopView:
        async with self._engine.connect() as conn:
            row = (await conn.execute(
                select(emergency_stops).where(emergency_stops.c.tenant_id == tenant_id)
            )).mappings().first()
        return EmergencyStopView.model_validate(dict(row)) if row else EmergencyStopView(tenant_id=tenant_id)

    async def set_stop(
        self, tenant_id: str, change: EmergencyStopChange, actor: str, now: datetime
    ) -> EmergencyStopView:
        async with self._engine.begin() as conn:
            await conn.execute(pg_insert(emergency_stops).values(
                tenant_id=tenant_id, active=False, version=0,
            ).on_conflict_do_nothing(index_elements=["tenant_id"]))
            current = (await conn.execute(
                select(emergency_stops).where(emergency_stops.c.tenant_id == tenant_id).with_for_update()
            )).mappings().one()
            if current["version"] != change.expected_version:
                raise AppError(409, "CONFLICT", "Emergency stop changed concurrently. Reload before changing it.")
            state = EmergencyStopView(
                tenant_id=tenant_id, active=change.active, version=current["version"] + 1,
                reason=change.reason, changed_by=actor, updated_at=now,
            )
            await conn.execute(update(emergency_stops).where(
                emergency_stops.c.tenant_id == tenant_id
            ).values(**state.model_dump()))
            await conn.execute(insert(emergency_stop_events).values(**state.model_dump()))
        return state

    async def stop_events(self, tenant_id: str) -> list[EmergencyStopEvent]:
        async with self._engine.connect() as conn:
            rows = (await conn.execute(select(emergency_stop_events).where(
                emergency_stop_events.c.tenant_id == tenant_id
            ).order_by(emergency_stop_events.c.id.desc()).limit(100))).mappings().all()
        return [EmergencyStopEvent.model_validate(dict(row)) for row in rows]
