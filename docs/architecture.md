# Architecture

```mermaid
flowchart LR
  subgraph Client
    UI[React queue UI]
    AG[Agent / requester]
  end
  UI -- /api --> NX[nginx]
  AG -- X-API-Key --> API
  NX --> API[FastAPI gate API]
  API --> AUTH[Key to principal map]
  API --> PROP[Proposer: schema-validated]
  API --> RISK[Risk engine: catalog + rules]
  API --> GATE[Approval gate: transitions]
  GATE --> REPO[(PostgreSQL: requests + audit)]
  GATE --> EXEC[Executor port: bounded retry, deadline]
  API --> OTEL[OpenTelemetry spans] --> JAEGER[Jaeger]
  API --> PROM[/metrics/]
```

## Request path for a submitted action
1. **Ingress.** `X-Request-ID` is accepted or generated. `X-API-Key` maps to tenant, caller and role.
   Identity never comes from the body (`extra=forbid`).
2. **Contract validation.** Pydantic rejects unknown fields, oversize payloads (8 KiB) and malformed types.
3. **Idempotency.** `Idempotency-Key` plus the payload hash decide between a new record, a replay (200)
   or a conflict (409).
4. **Classification.** `risk/engine.py` takes the highest of the catalog base tier and every rule verdict.
   Unknown action types are BLOCKED. The rules live one per file in `risk/rules/`.
5. **Routing.** LOW is auto-approved and executed. MEDIUM, HIGH and CRITICAL wait for a human with a
   tier-specific expiry. BLOCKED is recorded and never queued.
6. **Decision.** Every decision runs: role, tenant scope, self-approval, senior requirement, expiry, and
   payload binding, in that order. Each step is a transition module.
7. **Execution.** The payload is re-hashed. A mismatch revokes the approval. A match runs the executor
   under a deadline with a fixed retry budget. Before every attempt, including retries and policy-auto
   execution, the gate reads the tenant's durable emergency stop. An active stop denies admission with
   `409 EMERGENCY_STOP_ACTIVE` and an audit event, without consuming or rebinding the approval.
   A timeout is an unknown outcome and is never retried.
8. **Evidence.** Each step writes an audit event with actor, outcome and policy version. Payload values
   are not copied into the trail.

## State machine
```text
submit ──LOW──────────────► approved (policy) ──► executed | failed | unknown_outcome
   │
   ├──MEDIUM/HIGH/CRITICAL─► pending_approval ──approve──► approved ──execute──► executed
   │                              │   │  ▲                    │  ├─payload changed─► revoked
   │                              │   └escalate─► escalated ──┘  └─expiry─► expired
   │                              ├──deny──────► denied
   │                              ├──cancel────► cancelled
   │                              └──expiry────► expired
   └──BLOCKED──────────────► blocked
```

## Component map
| Path | Responsibility |
| --- | --- |
| `backend/app/main.py` | App factory, middleware, error envelope, router wiring |
| `backend/app/gate/service.py` | Orchestrates classification, transitions, persistence and execution |
| `backend/app/gate/transitions/*.py` | One module per state transition |
| `backend/app/risk/rules/*.py` | One module per risk rule |
| `backend/app/gate/sql_repo.py` | PostgreSQL adapter with optimistic concurrency |
| `backend/app/executor.py` | Executor port, fixture double, bounded `run_bounded` |
| `frontend/src/ApprovalQueue.tsx` | Animated queue: tier, diff, countdown, controls |

## Deployment shape
Compose runs `db` (PostgreSQL 16), `api` (FastAPI, one worker), `ui` (nginx serving the build and
proxying `/api`), and `tracing` (Jaeger). The API and database are internal; only the UI is published on
`127.0.0.1:5235`. Azure is described in `deploy/azure/main.bicep` as a reference and is not deployed.

## Durable emergency stop

`emergency_stops_v1` holds current tenant state and a monotonically increasing version.
`emergency_stop_events_v1` records the authenticated actor, reason, version, state and timestamp.
A senior approver changes state through `PUT /api/v1/emergency-stop`; all authenticated roles can read
their own tenant state/history. New tenants start inactive at version 0.

The SQL adapter inserts the initial row if needed, locks it with `FOR UPDATE`, checks the caller's
inspected version and commits the state change plus its audit event in one transaction.
Concurrent stale resumes fail with `409 CONFLICT`. Reads consult PostgreSQL for every attempt instead
of relying on a per-worker cached flag. Database failures do not enable execution.

Admission happens when the last stop check permits dispatch. Already admitted calls may finish;
there is no promise to cancel a remote side effect. Stopped requests keep their original TTL and
approved hash, so explicit resumption cannot revive an expired or changed approval. LOW submissions
are persisted before auto-execution admission; a denial leaves their auto-approved row available for
idempotent replay or later manual execution. Completed-action receipt replays do not dispatch again.

The UI's Emergency Stop page shows state and audited changes. Its role-limited controls and three-second
status refresh are usability features; authorization and enforcement remain in the backend service.
