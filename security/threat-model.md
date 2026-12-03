# Threat model (STRIDE) for the approval gate

Scope: the gate API, its PostgreSQL store, the executor port, and the UI. Out of scope: the agent that
proposes actions (treated as untrusted), the downstream systems the executor would reach.

| Threat | Example | Control in this build | Test or evidence | Residual risk |
| --- | --- | --- | --- | --- |
| Spoofing | Caller claims to be an approver in the body | Identity only from `X-API-Key`; body is `extra=forbid` | `test_body_cannot_forge_approver_or_requester` | Leaked key grants that identity. Keys are per-caller; rotation is deferred. |
| Spoofing | Same person uses two keys to self-approve | Self-approval compares caller identity, not key | `test_requester_cannot_approve_their_own_request_when_holding_approver_key` | A colluding second person can still approve. Two-person rule not modelled. |
| Tampering | Payload changed between approval and execution | SHA-256 binding; mismatch revokes the approval | `test_changed_payload_after_approval_revokes_it`, `test_execute_with_changed_payload_is_409_and_revokes` | Hash covers the payload the gate sees, not what the downstream system does with it. |
| Tampering | Model output sets `risk_tier: low` or `approved: true` | `ActionProposal` forbids extra fields; the gate ignores model-supplied state | `test_model_output_with_forbidden_or_malformed_fields_is_rejected`, `test_injected_instruction_in_task_cannot_lower_the_risk_tier` | Model still chooses a valid catalog action; risk rules decide tier, not the model. |
| Repudiation | Reviewer denies having approved | Audit event per step with actor, policy version, payload hash | `test_audit_trail_never_contains_payload_values` | No signed audit log yet (hash chain deferred). |
| Information disclosure | Another tenant reads a request | Every query filters by tenant; cross-tenant is 404 | `test_tenant_isolation_hides_other_tenant_requests`, `test_repository_never_leaks_across_tenants` | Single shared database; no row-level security policy yet. |
| Information disclosure | Payload values leak into logs or audit | Audit stores hashes only; access log off in the container | `test_audit_trail_never_contains_payload_values` | Payloads are stored in `approval_requests_v1` for review; retention is deferred. |
| Information disclosure | Path traversal in Code Explained | Allowlist of module slugs only | `test_code_explained_is_allowlisted`, `test_path_traversal_in_code_explained_is_refused` | None known. |
| Denial of service | Flood of submissions | Payload size cap (8 KiB), deadline cap, one worker | `test_payload_size_boundary_is_inclusive` | No rate limiting in the app. Gateway rate limiting is deferred. |
| Denial of service | Slow executor holds a request | `asyncio.timeout` deadline; timeout becomes unknown outcome | `test_timeout_yields_unknown_outcome_and_blocks_blind_retry` | Unknown outcomes need manual reconciliation. |
| Elevation of privilege | Requester approves or executes as a reviewer | Role checks precede every decision | `test_requester_key_cannot_escalate_privileges`, `test_role_limits_on_decisions` | Role mapping is static configuration. |
| Elevation of privilege | Ordinary approver decides an escalated request | Senior requirement enforced at decision time | `test_escalation_over_http`, `test_escalation_requires_senior_then_allows` | Senior list is a static config entry. |

## Human intervention paths
- Any pending request can be denied or escalated by an approver, or withdrawn by its requester.
- `POST /api/v1/actions/sweep-expired` expires overdue requests without a decision.
- Unknown outcomes are not retried. An operator reconciles using the request ID as the idempotency key.

## Secrets
`.env` is generated locally with random values and is git-ignored. `.env.example` contains placeholders only.
No credential is committed. Azure keys are passed as Container Apps secrets in the Bicep reference, not used here.
