# Observability queries

## Prometheus (scrape `http://127.0.0.1:5235/metrics` through nginx, or the API directly)
```promql
# Transitions per second by step and outcome
sum by (step, outcome) (rate(p35_gate_transitions_total[5m]))

# Share of submissions blocked by policy, per rule
sum by (rule) (increase(p35_policy_denials_total[1h]))

# Retry pressure: retries per execution
rate(p35_execution_retries_total[5m]) / clamp_min(sum(rate(p35_execution_outcomes_total[5m])), 1e-9)

# Unknown outcomes that need reconciliation
increase(p35_execution_outcomes_total{outcome="unknown_outcome"}[24h])

# p95 HTTP latency by route
histogram_quantile(0.95, sum by (le, route) (rate(p35_http_request_seconds_bucket[5m])))
```

## Jaeger (UI on `http://127.0.0.1:16735` in Compose)
- Service `p35-human-approval-gate`, operation `gate.classify`: classification cost per submission.
- Operation `gate.execute`: attribute `p35.approval_id` links an execution to its request.
- Filter by tag `p35.approval_id=<id>` to see the full trace for one request.

Tracing export is enabled when `OTEL_EXPORTER_OTLP_ENDPOINT` is set. In this verification run the
exporter was not pointed at a collector, so no trace was inspected in Jaeger (see docs/verification.md).

## Audit query (SQL)
```sql
SELECT e.created_at, e.step, e.actor, e.outcome, e.policy_version, r.risk_tier
FROM approval_audit_events_v1 e JOIN approval_requests_v1 r ON r.id = e.approval_id
WHERE e.tenant_id = 'learning-lab' ORDER BY e.id DESC LIMIT 50;
```
