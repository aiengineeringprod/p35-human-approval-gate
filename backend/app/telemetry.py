"""OpenTelemetry tracing (OTLP over HTTP when configured) and Prometheus metrics."""
from __future__ import annotations

from opentelemetry import trace
from prometheus_client import Counter, Histogram

GATE_TRANSITIONS = Counter(
    "p35_gate_transitions_total", "Gate state transitions by step and outcome", ["step", "outcome"]
)
POLICY_DENIALS = Counter("p35_policy_denials_total", "Actions blocked by risk rules", ["rule"])
EXECUTION_RETRIES = Counter("p35_execution_retries_total", "Bounded executor retries")
EXECUTION_OUTCOMES = Counter("p35_execution_outcomes_total", "Execution outcomes", ["outcome"])
REQUEST_LATENCY = Histogram(
    "p35_http_request_seconds", "HTTP request latency", ["method", "route", "status"]
)


def setup_tracing(endpoint: str, service_name: str) -> None:
    if not endpoint:
        return
    from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter
    from opentelemetry.sdk.resources import Resource
    from opentelemetry.sdk.trace import TracerProvider
    from opentelemetry.sdk.trace.export import BatchSpanProcessor

    provider = TracerProvider(resource=Resource.create({"service.name": service_name}))
    provider.add_span_processor(BatchSpanProcessor(OTLPSpanExporter(endpoint=f"{endpoint.rstrip('/')}/v1/traces")))
    trace.set_tracer_provider(provider)


def tracer() -> trace.Tracer:
    return trace.get_tracer("p35.approval-gate")
