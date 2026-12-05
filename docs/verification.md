# Verification

Latest run (2026-12-05): **fixture Docker Compose passed 177 backend, 20 frontend and 3 browser tests**.
The emergency-stop run below supersedes the original Docker limitation, not the live-cloud limitations.

Historical native build: **backend and frontend verified natively. Docker Compose was not run** because the
Docker engine did not respond (`docker info` timed out, and this run forbids restarting it). Live Azure was
not reachable, so everything ran in `MODEL_PROVIDER=fixture` mode.

## Historical native results

| Suite | Command | Result |
| --- | --- | --- |
| Backend, with PostgreSQL integration | `TEST_DATABASE_URL=...p35_test pytest -q` | **168 passed** |
| Backend, without a database | `pytest -q` | 164 passed, 4 skipped (the 4 `db` tests need `TEST_DATABASE_URL`) |
| Backend lint | `ruff check app tests` | clean |
| Frontend types | `tsc --noEmit` | clean |
| Frontend unit | `vitest run` (from a colon-free mirror) | **20 passed** (17 logic, 3 quiz content and component) |
| Frontend build | `vite build` | clean |
| Frontend end-to-end | `playwright test` against the live stack | **2 passed** (sign-in, knowledge base, quiz; requester sees no approve control) |
| Screenshots | `node e2e/capture-screenshots.mjs` | 10 captured into `docs/screenshots/` (queue, critical, audit, code, knowledge, API Explorer, quiz, submit, mobile, sign-in) |
| Load (declared workload) | `python eval/loadtest.py` | 400 requests, 4 workers: p50 19.1 ms, p95 31.6 ms, p99 42.6 ms, 205 req/s (last run, after the demo reset) |
| Regression dataset | `tests/unit/test_scenarios.py` | 24 risk cases replayed, all pass |

The Vitest and Playwright runs used a colon-free mirror in the session scratchpad, because the workspace
path contains a colon, which breaks Vitest's jsdom suites and some Vite tooling. The repository was not changed for this.

## Acceptance criteria to tests

| PRD criterion (section 12) | Evidence |
| --- | --- |
| Setup and execution from a clean checkout using documented commands | Native run verified: `pip install` into a venv, `uvicorn app.main:app`, `vite preview`. The Compose path was **not run**. See README. |
| API contracts and configuration are versioned | `api/openapi.json` exported from the live app (16 operations). `policy_version` on every record and event. `/api/v1` prefix. `test_health_metrics_and_openapi_documentation`, `test_session_and_catalog_are_exposed`. |
| At least 10 positive, negative and boundary cases | `test_risk_rules.py` (inclusive thresholds at 100000 and 1000000 cents, email domains, PII, scope); `test_contracts.py` (payload size at 8192 bytes, action-type pattern, deadline bounds, hash format); `test_scenarios.py` (24 cases). |
| Authorization and tenant isolation tests pass | `test_tenant_isolation_hides_other_tenant_requests`, `test_requester_sees_only_own_requests_and_others_get_404`, `test_auditor_is_read_only`, `test_role_limits_on_decisions`, `test_requester_key_cannot_escalate_privileges`, `test_repository_never_leaks_across_tenants`, `test_unknown_key_cannot_reach_another_tenant_by_guessing_ids`. |
| Timeout, retry and unknown-outcome behaviour demonstrated | `test_executor.py` (bounded retries, budget exhaustion, a timeout is never retried); `test_gate_service.py` (`test_transient_failure_is_retried_within_the_budget`, `test_retry_budget_exhaustion_fails_without_side_effect`, `test_timeout_yields_unknown_outcome_and_blocks_blind_retry`); `test_execution_failure_maps_to_502_and_timeout_to_504`. Live: the seed run produced `failed` and `unknown_outcome` records. |
| Traces and operational metrics are queryable | `/metrics` exposes `p35_gate_transitions_total`, `p35_policy_denials_total`, `p35_execution_retries_total`, `p35_execution_outcomes_total`, `p35_http_request_seconds` (checked live). Traces: OTLP export is wired and queries are in `observability/queries.md`, but **no trace was inspected in Jaeger**. |
| README includes architecture, local run, test, security, troubleshooting | `README.md`, `docs/architecture.md`, `security/threat-model.md`, this file. |
| Known limitations and deferred production controls documented | `README.md` section "Limitations and deferred controls". |

## PRD functional requirements, mapped

| PRD item | Where it is enforced and tested |
| --- | --- |
| 1 Validated request with tenant, caller, purpose, correlation | `contracts.ActionIn`, `deps.current_principal`, `X-Request-ID` middleware |
| 3 Validate model or external proposals before use | `agent/proposer.py`, `test_proposer.py`, `test_model_output_with_forbidden_or_malformed_fields_is_rejected` |
| 4 Deadlines, budgets, retry limits, cancellation | `executor.run_bounded`, `max_executor_retries`, `default_deadline_seconds` |
| 5 Persist state for idempotency, recovery and audit | `sql_repo.py`, `Idempotency-Key`, `approval_audit_events_v1` |
| 6 Structured result with evidence and error codes | `ActionView`, `ErrorEnvelope`, stable codes in `routers/actions.py` |
| 7 Health, readiness, metrics | `/health/live`, `/health/ready` (checks the database), `/metrics` |
| 8 Deterministic fixtures and replayable scenarios | `FixtureProvider`, `FixtureActionExecutor`, `eval/scenarios.v1.json`, `fixtures/seed_demo.py` |

## Historical unverified controls
- **Docker Compose**: not run. `docker compose config --quiet` and `up --build -d` were not executed.
- **Live Azure OpenAI**: not called. `AzureJsonChat` is untested against a real endpoint.
- **Jaeger traces**: the exporter is configured for the Compose collector, but no trace was inspected.
- **Container images**: the backend and UI Dockerfiles were not built.
- **Azure Bicep**: not compiled or deployed.
- **Load test scale**: 400 requests on one laptop, one worker. Not a capacity claim.
- **Signed audit log, retention jobs, rate limiting, key rotation, row-level security**: deferred (see README).

## Emergency-stop fixture Compose run (2026-12-05)

```bash
python3 .github/scripts/compose_ci.py --project-id p35 --browser
```

The portfolio harness invoked this standalone verifier with browser checks enabled.
[JSON evidence and redacted logs](../../../quality/ci-checks/p35-emergency-stop/results.json)
retain the command results, fixture provider, source digest and cleanup result.
Source was unchanged during the run:

```text
1feffa3b25d21343ad4af451e8379f6ad5d715e9d496f409358e728bced0dd8e
```

| Check | Result |
| --- | --- |
| Compose configuration, image builds and runtime/database readiness | passed |
| Backend suite, including PostgreSQL integration | **177 passed** |
| Complete backend Ruff check (`ruff check app tests`) | passed |
| Frontend Vitest | **20 passed** |
| TypeScript and Vite production build | passed |
| HTTP/OpenAPI/Swagger through the UI proxy | passed; **17 OpenAPI paths** |
| Playwright | **3 passed**, including senior stop/resume and blocked approved execution |
| Owned temporary stack/volume cleanup | passed |
| New emergency-stop screenshot | captured and copied to [project docs](screenshots/emergency-stop.png) |

The original ten screenshots remain historical; the emergency-stop screenshot is from this container run.
The API snapshot was exported from the validated backend image using newly generated fixture credentials.
Neither the verifier nor the export read the local `.env`. Existing databases/volumes were not migrated,
deleted or used for this campaign.

New tests verify already-approved execution is denied without a side effect or approval rebinding,
stop checks before retries and automatic LOW execution, unaffected foreign tenants, senior-only control,
stale resume conflicts, HTTP validation/denial envelopes, durable state after repository recreation,
concurrent PostgreSQL compare-and-set and ordered stop/resume audit records. Completed-action replays
still return their existing receipt without starting another executor attempt.

The stop is an **admission gate**, not remote cancellation: already admitted calls may finish.
This working-tree run is not a clean-checkout or hosted Actions result. No live Azure call/deployment,
process-kill recovery test, new load test, signed-audit review or external trace-collector verification
was performed. Acceptance remains unchecked.
