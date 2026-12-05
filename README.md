# P35: Human Approval Gate for Agent Actions

Agents propose actions. This service decides which ones need a person. Risk tiers come from an action
catalog and rules. Approvals are bound to the exact payload's SHA-256 digest, expire, can be escalated to a
senior approver, and can never be granted by the person who requested the action.

## Run with Docker Compose (primary path)

> The original native verification could not use Docker. Current container evidence is tracked separately
> in [verification](docs/verification.md); use the portable fixture Compose verifier below to reproduce it.

```bash
cd p35-human-approval-gate
cp .env.example .env            # replace each placeholder with: openssl rand -hex 32
docker compose config --quiet   # validate the file
docker compose up --build -d    # db, api, ui and tracing
curl -s http://127.0.0.1:5235/health/ready   # proxied to the API; expect {"status":"ready",...}
```

Then open `http://127.0.0.1:5235` and sign in with `P35_APPROVER_KEY` from `.env`.
API docs are at `http://127.0.0.1:5235/docs` (proxied). Jaeger is at `http://127.0.0.1:16735`.
Only the UI is published on the host. The API and PostgreSQL stay inside the Compose network.

Optional tests in containers: `docker compose --profile test run --rm tests` (backend) and
`docker compose --profile test run --rm ui-tests` (frontend).

## Screenshots

| Approval queue (approver) | Critical request with controls |
| --- | --- |
| ![Approval queue](docs/screenshots/approval-queue.png) | ![Critical](docs/screenshots/approval-queue-critical.png) |
| Submit an action | Audit trail |
| ![Submit](docs/screenshots/submit-action.png) | ![Audit](docs/screenshots/audit-trail.png) |
| Knowledge base: about, tiers and binding | Code Explained |
| ![About](docs/screenshots/knowledge-about.png) | ![Code](docs/screenshots/code-explained.png) |
| API Explorer | Check My Understanding |
| ![API](docs/screenshots/api-explorer.png) | ![Quiz](docs/screenshots/check-my-understanding.png) |
| Mobile width (390 px) | Sign in |
| ![Mobile](docs/screenshots/mobile-approval-queue.png) | ![Sign in](docs/screenshots/sign-in.png) |

![Emergency stop and durable audit history](docs/screenshots/emergency-stop.png)

## What it does
- **Risk tiers.** LOW executes automatically. MEDIUM, HIGH and CRITICAL need a human. Unknown action types
  are BLOCKED by default. Rules live one per file in `backend/app/risk/rules/`, and a rule can only raise a tier.
- **Payload binding.** An approval records the SHA-256 digest of the action type and canonical payload. The
  reviewer must send that digest. Executing a changed payload revokes the approval (409).
- **Separation of duties.** Self-approval, self-denial and self-escalation are refused with
  `SELF_APPROVAL_FORBIDDEN`, based on caller identity, so holding two keys does not help.
- **Expiry and escalation.** Each tier has a TTL (30, 10 and 5 minutes). Escalated requests need a
  `senior_approver`. `POST /api/v1/actions/sweep-expired` expires overdue requests.
- **Execution.** A fixture executor runs under a deadline with a bounded retry budget. A timeout is an
  unknown outcome that is never retried blindly.
- **Emergency stop.** A durable tenant-scoped gate is checked immediately before every executor attempt,
  including automatic LOW actions and retries. Only a senior approver may stop or explicitly resume it.
  Already admitted calls may finish; this is not remote cancellation. Approvals keep their original
  payload binding and TTL. A stale stop/resume write conflicts rather than clearing a newer stop.
- **Audit.** Every step is recorded with actor, outcome and policy version. Payload values are not copied in.

## Roles (set by API key, never by the body)
| Role | Can |
| --- | --- |
| requester (agent) | propose, submit, withdraw own, execute own approved request |
| approver | approve, deny or escalate requests (not their own) |
| senior_approver | approve or deny anything, including escalated and CRITICAL requests; stop/resume tenant execution |
| auditor | read the tenant's requests and audit trail; no decisions |

## Architecture
See `docs/architecture.md` for the request path, the state machine and the component map. The decision
record is `docs/ADR/0001-gate-state-in-postgresql.md`, which explains why LangGraph is not used.

Stack: FastAPI, Pydantic v2, SQLAlchemy 2 async with asyncpg, PostgreSQL 16, OpenTelemetry, Prometheus client,
React 19, TypeScript, Vite, nginx.

## Run natively (verified in this run)
Requires Python 3.11+, Node 22+, and a PostgreSQL 16 database.

```bash
# API (from the backend folder)
python3 -m venv .venv && . .venv/bin/activate && pip install '.[test]'
export DATABASE_URL="postgresql+asyncpg://user:pass@127.0.0.1:5432/p35"
export AUTH_KEYS='{"<32+ character key>":{"tenant_id":"learning-lab","caller_id":"approver-1","role":"approver"}}'
uvicorn app.main:app --host 127.0.0.1 --port 8235

# UI (from the frontend folder; proxies /api and /health to the API on 8235)
npm ci && npm run build
P35_API_URL=http://127.0.0.1:8235 node node_modules/vite/bin/vite.js preview --host 127.0.0.1 --port 5235
```

Seed one request per outcome: `python fixtures/seed_demo.py`, with the keys in the environment.

## Tests
- Backend: `cd backend && pytest -q`. Set `TEST_DATABASE_URL` to a database whose name contains `p35_test` to run the PostgreSQL integration tests.
- Frontend: `npm test` (Vitest), `node node_modules/typescript/bin/tsc`, `npm run build`.
- End-to-end: `P35_APPROVER_KEY=... node node_modules/@playwright/test/cli.js test`.
- Screenshots: `node e2e/capture-screenshots.mjs`, after starting the stack, with both keys set.
- Load: `python eval/loadtest.py`.

Counts and results are in `docs/verification.md`.

## Contracts
- `api/openapi.json` is the live spec exported from the running app. Swagger UI: `/docs`. Raw: `/openapi.json`.
- Errors use `{"error": {"code", "message"}, "request_id"}`. Codes include `UNAUTHENTICATED`, `FORBIDDEN`,
  `SELF_APPROVAL_FORBIDDEN`, `ESCALATION_REQUIRED`, `APPROVAL_EXPIRED`, `PAYLOAD_HASH_MISMATCH`,
  `PAYLOAD_CHANGED_AFTER_APPROVAL`, `IDEMPOTENCY_CONFLICT`, `CONFLICT`, `EXECUTOR_UNAVAILABLE` (502),
  `DEPENDENCY_TIMEOUT` (504) and `UNKNOWN_REMOTE_OUTCOME` (409).

### Emergency-stop API and UI

The **Emergency Stop** left-menu page shows the current gate and its stop/resume audit history.
All authenticated roles can inspect their tenant; only `senior_approver` can change it.

| Operation | Contract |
| --- | --- |
| `GET /api/v1/emergency-stop` | Current tenant state; a new tenant starts inactive at version 0 |
| `PUT /api/v1/emergency-stop` | Strict boolean `active`, 5-300 character `reason`, nonnegative integer `expected_version`; senior only |
| `GET /api/v1/emergency-stop/events` | Newest 100 tenant-scoped change events |

Each change and its audit event commit in one transaction. PostgreSQL row locking and the inspected
version prevent concurrent stale resumes. State is shared across API instances and survives repository
recreation. A stopped execution returns `409 EMERGENCY_STOP_ACTIVE`, audits the denial, and leaves the
approval unconsumed. LOW submissions persist their auto-approved request before this denial; find it
in the queue or replay the submission key, then execute after an explicit resume.

Reproduce the complete fixture browser gate:

```bash
python3 .github/scripts/compose_ci.py --project-id p35 --browser
```

This generates temporary credentials for all approval roles without reading your local `.env`.

## Security
The threat model is in `security/threat-model.md` (STRIDE, with a test for each row). Highlights:
- Identity comes only from `X-API-Key`. Request bodies reject unknown fields.
- Model output is validated against a strict schema and cannot set tier or approval state.
- Tenant scope is enforced in every repository method. Cross-tenant access returns 404.
- Fault injection is controlled by `FIXTURE_FAULTS_ENABLED`. Set it to `false` in shared environments.
- `.env` is git-ignored and holds only local random values. Nothing secret is committed.

## Troubleshooting
- **401 UNAUTHENTICATED.** The key is missing or not in `AUTH_KEYS`. Keys must be 32+ characters.
- **409 PAYLOAD_HASH_MISMATCH.** The request changed since you reviewed it. Reload and review the new hash.
- **409 PAYLOAD_CHANGED_AFTER_APPROVAL.** The payload differs from the approved one, so the approval was revoked. Submit a new request.
- **409 APPROVAL_EXPIRED.** The window passed. Submit again; the old record is `expired`.
- **409 EMERGENCY_STOP_ACTIVE.** New execution attempts are blocked. A senior must explicitly resume;
  the original approval still needs to satisfy its hash and expiry checks.
- **403 ESCALATION_REQUIRED.** The request was escalated or is CRITICAL. A senior approver must decide.
- **504 DEPENDENCY_TIMEOUT.** The outcome is unknown. Do not retry. Check the downstream system by request ID.
- **`/health/ready` returns 503.** PostgreSQL is not reachable from the API. Check `DATABASE_URL`.
- **Vitest or Vite fails with a colon in the path.** Run the frontend tests from a copy whose path has no colon.

## Limitations and deferred controls
- The original native run did not execute Compose; see [verification](docs/verification.md) for newer evidence.
- Azure OpenAI is wired behind a provider adapter but was not called. Fixture mode is the default.
- No LangGraph graph: the gate is a transition table over durable rows (ADR 0001).
- Not implemented: a signed or hash-chained audit log, retention and deletion jobs, rate limiting at the edge,
  key rotation and per-caller key management, row-level security, multi-approver quorum, a real downstream
  executor (the executor is a fixture double), and a production Azure deployment (Bicep is a reference only).
- Load numbers come from one laptop and one worker. They are not a capacity claim.

## Bind mounts replaced by build-time copies

Docker Desktop cannot bind-mount from a path containing a colon, so these mounts were replaced by copying the content into the image at build time. Runtime paths are unchanged.

- `tests` service: `./eval` is now baked into the test image at `/eval` (`backend/Dockerfile` test stage, via `additional_contexts`).

After editing these files, rebuild with `docker compose build <service>`.

<!-- COMPOSE_CI:START -->
## Portable Compose CI

The [Compose CI workflow](.github/workflows/compose-ci.yml) runs on pull requests,
pushes to `main`/`master`, and manual dispatch. It builds images, executes backend
and frontend tests, starts a fresh fixture stack, and checks readiness, OpenAPI
and Swagger through the UI proxy.
Browser scenarios are not part of this project's baseline CI gate.

Run the same checks from this project directory:

```bash
python3 .github/scripts/compose_ci.py --project-id p35
```

CI generates temporary credentials from `.env.example`; it does not read or
overwrite your `.env`. It removes only its own temporary Compose stack and volumes.
Safe summaries, redacted logs and available browser screenshots are written to
`ci-artifacts/` (git-ignored). No Azure credentials or paid model calls are required.

Workflow presence/configuration validation is not a hosted CI success claim,
live Azure verification or production certification.
<!-- COMPOSE_CI:END -->
