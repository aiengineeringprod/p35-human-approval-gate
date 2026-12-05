"""Relational schema (SQLAlchemy Core). deploy/init.sql mirrors these definitions for Compose."""
from __future__ import annotations

from sqlalchemy import (
    BigInteger,
    Boolean,
    Column,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    MetaData,
    String,
    Table,
    UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import JSONB

metadata = MetaData()

approval_requests = Table(
    "approval_requests_v1",
    metadata,
    Column("id", String(36), primary_key=True),
    Column("tenant_id", String(80), nullable=False),
    Column("requester_id", String(80), nullable=False),
    Column("purpose", String(200), nullable=False),
    Column("action_type", String(40), nullable=False),
    Column("payload", JSONB, nullable=False),
    Column("payload_hash", String(64), nullable=False),
    Column("reference_payload", JSONB, nullable=True),
    Column("diff", JSONB, nullable=False),
    Column("risk_tier", String(12), nullable=False),
    Column("rule_codes", JSONB, nullable=False),
    Column("status", String(24), nullable=False),
    Column("route", String(12), nullable=False),
    Column("approver_id", String(80), nullable=True),
    Column("approved_hash", String(64), nullable=True),
    Column("decision_reason", String(300), nullable=True),
    Column("escalated", Boolean, nullable=False, default=False),
    Column("expires_at", DateTime(timezone=True), nullable=True),
    Column("decided_at", DateTime(timezone=True), nullable=True),
    Column("executed_at", DateTime(timezone=True), nullable=True),
    Column("execution_attempts", Integer, nullable=False, default=0),
    Column("execution_outcome", String(24), nullable=True),
    Column("error_code", String(64), nullable=True),
    Column("idempotency_key", String(128), nullable=False),
    Column("deadline_seconds", Float, nullable=False),
    Column("policy_version", String(40), nullable=False),
    Column("request_id", String(64), nullable=False),
    Column("trace_id", String(32), nullable=False),
    Column("version", Integer, nullable=False),
    Column("created_at", DateTime(timezone=True), nullable=False),
    Column("updated_at", DateTime(timezone=True), nullable=False),
    UniqueConstraint("tenant_id", "idempotency_key", name="uq_approval_idempotency"),
)

audit_events = Table(
    "approval_audit_events_v1",
    metadata,
    Column("id", BigInteger, primary_key=True, autoincrement=True),
    Column(
        "approval_id",
        String(36),
        ForeignKey("approval_requests_v1.id", ondelete="CASCADE"),
        nullable=False,
    ),
    Column("tenant_id", String(80), nullable=False),
    Column("step", String(32), nullable=False),
    Column("action", String(64), nullable=False),
    Column("actor", String(120), nullable=False),
    Column("outcome", String(32), nullable=False),
    Column("policy_version", String(40), nullable=False),
    Column("trace_id", String(32), nullable=False),
    Column("detail", JSONB, nullable=False),
    Column("created_at", DateTime(timezone=True), nullable=False),
)

emergency_stops = Table(
    "emergency_stops_v1", metadata,
    Column("tenant_id", String(80), primary_key=True),
    Column("active", Boolean, nullable=False),
    Column("version", Integer, nullable=False),
    Column("reason", String(300), nullable=True),
    Column("changed_by", String(80), nullable=True),
    Column("updated_at", DateTime(timezone=True), nullable=True),
)

emergency_stop_events = Table(
    "emergency_stop_events_v1", metadata,
    Column("id", BigInteger, primary_key=True, autoincrement=True),
    Column("tenant_id", String(80), nullable=False),
    Column("active", Boolean, nullable=False),
    Column("version", Integer, nullable=False),
    Column("reason", String(300), nullable=False),
    Column("changed_by", String(80), nullable=False),
    Column("updated_at", DateTime(timezone=True), nullable=False),
)
