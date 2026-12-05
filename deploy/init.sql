-- P35 human approval gate schema. Applied on first container start by the postgres image.
-- The API runs the same statements idempotently at startup (app/db.py create_all from app/models.py).

CREATE TABLE IF NOT EXISTS approval_requests_v1 (
    id varchar(36) PRIMARY KEY,
    tenant_id varchar(80) NOT NULL,
    requester_id varchar(80) NOT NULL,
    purpose varchar(200) NOT NULL,
    action_type varchar(40) NOT NULL,
    payload jsonb NOT NULL,
    payload_hash varchar(64) NOT NULL,
    reference_payload jsonb,
    diff jsonb NOT NULL,
    risk_tier varchar(12) NOT NULL CHECK (risk_tier IN ('low', 'medium', 'high', 'critical', 'blocked')),
    rule_codes jsonb NOT NULL,
    status varchar(24) NOT NULL CHECK (status IN ('pending_approval', 'escalated', 'approved', 'denied',
        'cancelled', 'expired', 'revoked', 'executed', 'unknown_outcome', 'failed', 'blocked')),
    route varchar(12) NOT NULL CHECK (route IN ('auto', 'approval', 'blocked')),
    approver_id varchar(80),
    approved_hash varchar(64),
    decision_reason varchar(300),
    escalated boolean NOT NULL DEFAULT false,
    expires_at timestamptz,
    decided_at timestamptz,
    executed_at timestamptz,
    execution_attempts integer NOT NULL DEFAULT 0,
    execution_outcome varchar(24),
    error_code varchar(64),
    idempotency_key varchar(128) NOT NULL,
    deadline_seconds double precision NOT NULL,
    policy_version varchar(40) NOT NULL,
    request_id varchar(64) NOT NULL,
    trace_id varchar(32) NOT NULL,
    version integer NOT NULL,
    created_at timestamptz NOT NULL,
    updated_at timestamptz NOT NULL,
    CONSTRAINT uq_approval_idempotency UNIQUE (tenant_id, idempotency_key)
);

CREATE INDEX IF NOT EXISTS approval_requests_status_idx ON approval_requests_v1 (tenant_id, status);

CREATE TABLE IF NOT EXISTS approval_audit_events_v1 (
    id bigserial PRIMARY KEY,
    approval_id varchar(36) NOT NULL REFERENCES approval_requests_v1 (id) ON DELETE CASCADE,
    tenant_id varchar(80) NOT NULL,
    step varchar(32) NOT NULL,
    action varchar(64) NOT NULL,
    actor varchar(120) NOT NULL,
    outcome varchar(32) NOT NULL,
    policy_version varchar(40) NOT NULL,
    trace_id varchar(32) NOT NULL,
    detail jsonb NOT NULL DEFAULT '{}'::jsonb,
    created_at timestamptz NOT NULL
);

CREATE INDEX IF NOT EXISTS approval_audit_request_idx ON approval_audit_events_v1 (approval_id, id);

CREATE TABLE IF NOT EXISTS emergency_stops_v1 (
    tenant_id varchar(80) PRIMARY KEY,
    active boolean NOT NULL,
    version integer NOT NULL,
    reason varchar(300),
    changed_by varchar(80),
    updated_at timestamptz
);

CREATE TABLE IF NOT EXISTS emergency_stop_events_v1 (
    id bigserial PRIMARY KEY,
    tenant_id varchar(80) NOT NULL,
    active boolean NOT NULL,
    version integer NOT NULL,
    reason varchar(300) NOT NULL,
    changed_by varchar(80) NOT NULL,
    updated_at timestamptz NOT NULL
);
