"""PostgreSQL integration. Runs only when TEST_DATABASE_URL points at a database whose name contains p35_test."""
import uuid
from datetime import UTC, datetime

import pytest
from sqlalchemy import text

from app.db import create_engine_for, create_schema
from app.errors import AppError
from app.gate.record import ApprovalRecord, AuditEvent
from app.gate.sql_repo import SqlApprovalRepository

pytestmark = pytest.mark.db


@pytest.fixture
async def repo(test_database_url):
    engine = create_engine_for(test_database_url)
    await create_schema(engine)
    async with engine.begin() as conn:
        await conn.execute(text("TRUNCATE approval_audit_events_v1, approval_requests_v1 CASCADE"))
    yield SqlApprovalRepository(engine)
    await engine.dispose()


def record(key: str) -> ApprovalRecord:
    now = datetime.now(UTC)
    return ApprovalRecord(
        id=str(uuid.uuid4()), tenant_id="t1", requester_id="agent-1", purpose="purpose text",
        action_type="transfer_funds", payload={"amount_cents": 250000}, payload_hash="a" * 64,
        reference_payload=None, diff=[], risk_tier="high", rule_codes=["AMOUNT_HIGH"], status="pending_approval",
        route="approval", idempotency_key=key, deadline_seconds=5, policy_version="v1",
        request_id="rid-sql-0001", trace_id="0" * 32, created_at=now, updated_at=now, expires_at=now,
    )


async def test_insert_read_and_idempotency_constraint(repo):
    rec = record("sql-idem-0001")
    await repo.add(rec)
    assert (await repo.get("t1", rec.id)).payload == {"amount_cents": 250000}
    assert await repo.get("t2", rec.id) is None
    with pytest.raises(AppError) as info:
        await repo.add(record("sql-idem-0001"))
    assert info.value.code == "IDEMPOTENCY_CONFLICT"


async def test_optimistic_concurrency_rejects_stale_writes(repo):
    rec = record("sql-cas-00001")
    await repo.add(rec)
    fresh = await repo.get("t1", rec.id)
    fresh.status = "approved"
    fresh.version = 2
    await repo.save(fresh, 1)
    stale = await repo.get("t1", rec.id)
    stale.version = 1
    stale.status = "denied"
    with pytest.raises(AppError) as info:
        await repo.save(stale, 1)
    assert info.value.code == "CONFLICT"


async def test_audit_events_persist_in_order(repo):
    rec = record("sql-audit-0001")
    await repo.add(rec)
    now = datetime.now(UTC)
    for step in ("submit", "approve"):
        await repo.append_event(AuditEvent(approval_id=rec.id, tenant_id="t1", step=step, action=step,
                                           actor="x", outcome="ok", policy_version="v1", trace_id="0" * 32,
                                           detail={}, created_at=now))
    assert [e.step for e in await repo.events("t1", rec.id)] == ["submit", "approve"]


async def test_ping_and_readiness_against_postgres(repo):
    assert await repo.ping() is True


async def test_stop_survives_repository_recreation_and_concurrent_stale_resume_is_rejected(repo):
    import asyncio

    from app.contracts import EmergencyStopChange

    tenant = f"stop-{uuid.uuid4()}"
    change = EmergencyStopChange(active=True, reason="Contain incident", expected_version=0)
    await repo.set_stop(tenant, change, "senior", datetime.now(UTC))
    fresh = SqlApprovalRepository(repo._engine)
    assert (await fresh.get_stop(tenant)).active
    resume = EmergencyStopChange(active=False, reason="Resolve incident", expected_version=1)
    outcomes = await asyncio.gather(
        *(fresh.set_stop(tenant, resume, "senior", datetime.now(UTC)) for _ in range(2)),
        return_exceptions=True,
    )
    assert sum(isinstance(outcome, AppError) and outcome.code == "CONFLICT" for outcome in outcomes) == 1
    assert (await fresh.get_stop(tenant)).version == 2
    events = await fresh.stop_events(tenant)
    assert [event.active for event in events] == [False, True]
    assert await fresh.stop_events(tenant + "-other") == []
