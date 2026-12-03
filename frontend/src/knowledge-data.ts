export interface Question {
  prompt: string;
  options: string[];
  correct: number;
  explanation: string;
}

export const glossary: [string, string][] = [
  ["Approval gate", "The component that decides whether an agent action may run, and records why."],
  ["Risk tier", "low, medium, high, critical or blocked. Chosen by the catalog base tier plus rules that can only raise it."],
  ["Blocked (default deny)", "An action type not in the catalog. It is refused and never queued for a human to approve."],
  ["Payload hash", "SHA-256 over the action type and canonical JSON payload. An approval records this digest."],
  ["Payload binding", "The rule that an approval covers exactly one payload. Any change revokes the approval."],
  ["Revoked", "Terminal state reached when an approved payload is changed before execution. It cannot be reused."],
  ["Separation of duties", "The requester can never approve, deny or escalate their own request, even holding a second key."],
  ["Escalation", "A pending request moved to a senior approver. Only a senior_approver may decide it afterwards."],
  ["Expiry window", "A tier-specific TTL after which the approval is dead. Checked at every decision and at execution."],
  ["Sweep", "An operator action that marks every overdue open request as expired in one call."],
  ["Idempotency key", "A client header that makes a submission safe to repeat. A replay returns the same record."],
  ["Bounded retry", "Retries for failures known to be before any side effect, within a fixed attempt budget."],
  ["Unknown outcome", "A timeout after a side effect may have started. It is never retried blindly; reconcile by key."],
  ["Fault injection", "Deterministic failures (transient, always transient, slow) used to demonstrate retry and timeout behaviour."],
  ["Tenant scope", "Every read and write is filtered by tenant. Another tenant's request looks like it does not exist (404)."],
  ["Audit event", "A step, actor, outcome and policy version. Payload values are never copied into the trail."],
  ["Policy version", "The identifier of the rule set that produced a decision. It is stored on every request and event."],
  ["Optimistic concurrency", "Each save checks the version it read. A stale write returns 409 CONFLICT instead of overwriting."],
];

export const tools: [string, string, string][] = [
  ["FastAPI", "Typed routes, dependency injection for auth, and OpenAPI generated from the code.", "backend/app/main.py"],
  ["Pydantic v2", "Strict contracts. extra=forbid stops model output or clients from setting tier or approval fields.", "backend/app/contracts.py"],
  ["SQLAlchemy 2 + asyncpg", "Async PostgreSQL access with optimistic concurrency via UPDATE ... WHERE version.", "backend/app/gate/sql_repo.py"],
  ["PostgreSQL 16", "Durable approval state and an append-only audit table, with a uniqueness constraint on idempotency keys.", "deploy/init.sql"],
  ["Pure transition modules", "One module per gate state change. The table in states.py is tested against every module.", "backend/app/gate/transitions/"],
  ["OpenTelemetry", "Spans for classification, execution and each decision, exported over OTLP when configured.", "backend/app/telemetry.py"],
  ["Prometheus client", "Counters for transitions, policy denials, retries and execution outcomes, served on /metrics.", "backend/app/telemetry.py"],
  ["pytest + pytest-asyncio + httpx", "Unit, contract, adversarial and PostgreSQL integration tests. Fake clock for expiry.", "backend/tests/"],
  ["React 19 + TypeScript + Vite", "The approval queue UI. The state logic is pure and tested in isolation.", "frontend/src/"],
  ["nginx (unprivileged)", "Serves the built UI and proxies /api and /health to the API inside Compose.", "frontend/nginx.conf.template"],
  ["Vitest + Playwright", "Unit tests for the UI logic and an end-to-end smoke test with screenshots.", "frontend/e2e/"],
  ["LangGraph (not used)", "Considered for durable graphs. Not needed: the gate's durable state is plain rows, so ADR 0001 explains the choice.", "docs/ADR/0001-gate-state-in-postgresql.md"],
];

export const quizzes: Record<string, Question[]> = {
  "Gate Fundamentals": [
    {
      prompt: "Why does the gate decide in the backend rather than in the agent or the UI?",
      options: ["The agent is slower", "Authorization must be enforced at the final point where the effect happens", "The UI cannot show tables", "Only the browser can hold keys"],
      correct: 1,
      explanation: "A client-side or model-side check can be bypassed. The enforcement point must sit where the side effect is authorised.",
    },
    {
      prompt: "Who supplies the tenant and caller identity for an action?",
      options: ["The request body, as tenant_id and caller_id", "The model output", "The API key, mapped to tenant, caller and role", "The Idempotency-Key header"],
      correct: 2,
      explanation: "The body forbids unknown fields, so identity can only come from the key the server already trusts.",
    },
    {
      prompt: "What does an action type missing from the catalog receive?",
      options: ["LOW, so it runs automatically", "MEDIUM, so a human reviews it", "BLOCKED, refused and never queued", "CRITICAL, so a senior approves it"],
      correct: 2,
      explanation: "Default deny: an unknown action cannot be approved, because nobody has classified its risk.",
    },
    {
      prompt: "Which request header makes a submission safe to repeat?",
      options: ["X-Request-ID", "Idempotency-Key", "Authorization", "Idempotent-Replayed"],
      correct: 1,
      explanation: "The Idempotency-Key is stored with the request. A replay returns the same record, and a different payload under the same key is a conflict.",
    },
    {
      prompt: "What does a LOW-tier action do?",
      options: ["Waits for one approver", "Is auto-approved by policy and then executed", "Is sent to the audit log only", "Expires in five minutes"],
      correct: 1,
      explanation: "Low-risk read-only actions skip the human step by policy. They are still recorded with the policy version.",
    },
    {
      prompt: "Which fields does the audit trail store for each step?",
      options: ["The full payload and the card number", "Step, actor, outcome, policy version and the payload hash", "Only the model's reasoning", "Nothing, to save space"],
      correct: 1,
      explanation: "The trail is for evidence. It stores hashes and outcomes, not payload values, to minimise retained personal data.",
    },
    {
      prompt: "Why is the risk tier stored on the request rather than recomputed each time?",
      options: ["Recomputing is illegal", "The decision must be reproducible from the stored policy version and inputs", "The UI needs a cache", "PostgreSQL cannot run rules"],
      correct: 1,
      explanation: "A stored tier plus policy version lets an auditor explain a past decision even after the rules change.",
    },
  ],
  "Risk Tiers and Payload Binding": [
    {
      prompt: "A transfer of exactly 1,000.00 (100000 cents) is HIGH. What is the boundary rule?",
      options: ["Exclusive: 1,000.00 is still MEDIUM", "Inclusive: the threshold itself is HIGH", "Only amounts above 10,000 are flagged", "Thresholds do not apply to transfers"],
      correct: 1,
      explanation: "Boundaries are inclusive in the rule. Tests check both sides of each threshold.",
    },
    {
      prompt: "What does an approval bind to?",
      options: ["The requester's name", "The SHA-256 digest of the action type and exact payload", "The approver's session cookie", "The time of day only"],
      correct: 1,
      explanation: "The digest pins the approval to one exact payload, so the reviewer and the executor must agree on the same bytes.",
    },
    {
      prompt: "The reviewer approves hash X, but the request now hashes to Y. What happens?",
      options: ["The approval is applied to Y silently", "409 PAYLOAD_HASH_MISMATCH and no state change", "The request is auto-approved", "The request is deleted"],
      correct: 1,
      explanation: "A stale review is rejected. The reviewer must reload and inspect the current payload.",
    },
    {
      prompt: "An approved payload is changed before execution. What is the correct outcome?",
      options: ["Execute the new payload, since it was only a typo fix", "Revoke the approval, so it can never be used", "Keep it approved for ten more minutes", "Downgrade the risk tier"],
      correct: 1,
      explanation: "A changed payload invalidates the approval. Reusing it for different content would defeat the review.",
    },
    {
      prompt: "A delete_records action with scope 'all' is which tier?",
      options: ["LOW", "MEDIUM", "HIGH", "CRITICAL"],
      correct: 3,
      explanation: "The destructive-scope rule raises the base HIGH tier to CRITICAL. The highest verdict wins.",
    },
    {
      prompt: "Why can a rule only raise the tier, never lower it?",
      options: ["Lowering is slower", "A model or clever input must not be able to talk its way into a lower risk tier", "Lower tiers are not stored", "It is a PostgreSQL limitation"],
      correct: 1,
      explanation: "The engine takes the maximum of the base tier and every verdict. No input can reduce the result.",
    },
    {
      prompt: "Why does the hash include the action type?",
      options: ["To make hashes longer", "So that changing the type (for example delete to read) also breaks the binding", "It is required by SHA-256", "To sort the audit trail"],
      correct: 1,
      explanation: "Binding covers the whole action. Swapping the type under the same payload is also a payload change.",
    },
  ],
  "Separation of Duties and Escalation": [
    {
      prompt: "An agent's requester key and an approver key both belong to the same person (alice). Can alice approve her own request?",
      options: ["Yes, because the keys are different", "No: the caller identity matches and the request is refused with 403", "Yes, if the tier is LOW", "Only with an auditor key"],
      correct: 1,
      explanation: "Self-approval is checked on the caller identity, not the key. Holding two keys does not create a second person.",
    },
    {
      prompt: "A HIGH request is escalated by an approver. Who can decide it next?",
      options: ["Any approver", "Only a senior_approver who is not the requester", "The requester, to confirm", "Nobody, it is locked"],
      correct: 1,
      explanation: "Escalation raises the decision level. An ordinary approver receives ESCALATION_REQUIRED.",
    },
    {
      prompt: "What role does an auditor have in the gate?",
      options: ["Approve critical requests", "Read requests and audit events for the whole tenant, with no decisions", "Execute actions for the requester", "Change the policy version"],
      correct: 1,
      explanation: "Auditors are read-only. Mixing audit and decision rights would weaken separation of duties.",
    },
    {
      prompt: "Which check runs first when an approver submits a decision?",
      options: ["Payload hash", "Role and tenant scope, then self-approval, then senior requirement", "Expiry", "Execution"],
      correct: 1,
      explanation: "The order is authorisation first. Cheap, identity-based refusals come before any state-dependent checks.",
    },
    {
      prompt: "A critical-tier request arrives with no escalation. Who must decide it?",
      options: ["Any approver", "A senior approver", "The agent that proposed it", "Nobody"],
      correct: 1,
      explanation: "Critical risk always needs a senior approver, whether or not anyone escalated it.",
    },
    {
      prompt: "Why does a denial end the request rather than letting it return to pending?",
      options: ["Denial is free", "The decision is final and evidence-bearing; the agent must submit a new, reviewable request", "Pending is a database bug", "Denied requests are auto-deleted"],
      correct: 1,
      explanation: "Denied is terminal so a rejected payload cannot be re-approved quietly through the same record.",
    },
    {
      prompt: "A reviewer sends an approval after the window has passed. What is returned?",
      options: ["200 approved", "409 APPROVAL_EXPIRED, and the request is marked expired", "403 FORBIDDEN", "202 accepted, pending a sweep"],
      correct: 1,
      explanation: "Expiry is checked at decision time. The stale approval is rejected with a stable code.",
    },
  ],
  "Reliability and Unknown Outcomes": [
    {
      prompt: "The executor fails before any side effect with a transient 503. What happens?",
      options: ["Immediate, unlimited retries", "A bounded retry with backoff, then FAILED if the budget runs out", "The approval is silently reissued", "The request is marked executed"],
      correct: 1,
      explanation: "Only failures known to be before the effect are retried, and the budget is fixed by configuration.",
    },
    {
      prompt: "The executor times out. The effect may or may not have happened. What does the gate do?",
      options: ["Retry immediately", "Mark UNKNOWN_OUTCOME and refuse blind retries; reconcile by key", "Mark it executed", "Mark it denied"],
      correct: 1,
      explanation: "Retrying an action that may already have run can duplicate money or messages. Reconciliation is safer.",
    },
    {
      prompt: "A client repeats an execute call after the action succeeded. What is the result?",
      options: ["A second side effect", "The same executed record, with no second side effect", "A 500 error", "The approval is revoked"],
      correct: 1,
      explanation: "Execution is idempotent by state and by the executor's per-key receipt. Replays are safe.",
    },
    {
      prompt: "Why are the deadline and retry budget configured rather than hard-coded?",
      options: ["Constants are forbidden", "Operators can tune them per environment and the policy records what was used", "Hard-coded numbers cannot be tested", "The database needs them"],
      correct: 1,
      explanation: "Configuration keeps the behaviour explicit and reviewable, and the settings are visible through the session endpoint.",
    },
    {
      prompt: "Which HTTP status does a failed execution return after the retry budget is exhausted?",
      options: ["200", "409", "502 EXECUTOR_UNAVAILABLE", "504 only"],
      correct: 2,
      explanation: "502 says the dependency failed before the effect. 504 with DEPENDENCY_TIMEOUT is reserved for unknown remote outcomes.",
    },
    {
      prompt: "Why must readiness check the database rather than only report that the process is alive?",
      options: ["Liveness is wrong", "A process that cannot reach its state store must not receive decisions", "Readiness is cosmetic", "Only the UI calls readiness"],
      correct: 1,
      explanation: "Readiness gates traffic. If the store is down, accepting decisions would risk losing evidence.",
    },
    {
      prompt: "Two reviewers approve the same request at the same moment. What prevents a double transition?",
      options: ["Nothing; both succeed", "Optimistic concurrency: the second write fails with 409 CONFLICT", "The UI disables one button", "The agent retries"],
      correct: 1,
      explanation: "Each save checks the version it read. The loser of the race gets a clear conflict instead of overwriting state.",
    },
  ],
};
