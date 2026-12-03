# ADR 0001: Gate state in PostgreSQL, transitions as plain modules

**Status:** accepted for P35.

## Context
The approval gate must survive restarts, reject stale decisions, keep an audit trail, and let a
reviewer decide hours after submission. The standard suggests LangGraph for stateful workflows.

## Decision
- Durable state is ordinary rows in `approval_requests_v1` and `approval_audit_events_v1`.
  Optimistic concurrency uses a `version` column: `UPDATE ... WHERE version = expected`.
- Each state change is one module under `backend/app/gate/transitions/`, with `SOURCES`, `TARGET`,
  `check` and `apply`. `LEGAL_TRANSITIONS` in `states.py` is the table the tests check against.
- LangGraph is **not** used in this project. A graph checkpointer would store a paused graph
  waiting for a human. Here the wait is a row with an expiry, so the same durability needs no
  graph runtime. This is a deliberate deviation from the standard, recorded here.

## Consequences
- Every transition is testable without a database (in-memory repository plus a fake clock).
- The state table is explicit, so an illegal move is a `409 INVALID_TRANSITION`, not a silent edit.
- Adding a graph-based agent later (for example a planner that calls the gate) would sit outside this
  package and call the same HTTP API.
