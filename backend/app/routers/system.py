"""Operations and session routes: liveness, readiness, metrics, and the caller's session."""
from __future__ import annotations

from fastapi import APIRouter, Depends, Request, Response
from fastapi.responses import JSONResponse
from prometheus_client import CONTENT_TYPE_LATEST, generate_latest

from app.auth import Principal
from app.contracts import SessionView
from app.deps import current_principal
from app.risk.base import RiskTier
from app.risk.catalog import ACTION_CATALOG
from app.risk.engine import ttl_seconds
from app.risk.rules import RULES

ops = APIRouter(tags=["Operations"])
api = APIRouter(prefix="/api/v1", tags=["Session"])


@ops.get("/health/live", summary="Process liveness", description="Returns ok while the process serves requests.")
async def live() -> dict[str, str]:
    return {"status": "ok"}


@ops.get(
    "/health/ready",
    summary="Readiness including the database",
    description="Returns 200 when the repository answers a ping, otherwise 503.",
)
async def ready(request: Request) -> JSONResponse:
    try:
        await request.app.state.repo.ping()
        return JSONResponse({"status": "ready", "checks": {"database": "ok"}})
    except Exception:  # noqa: BLE001 - readiness reports any dependency failure
        return JSONResponse(
            status_code=503,
            content={"error": {"code": "DEPENDENCY_UNAVAILABLE", "message": "Database not reachable."},
                     "request_id": request.state.request_id},
        )


@ops.get("/metrics", summary="Prometheus metrics", description="Counters for transitions, retries and denials.")
async def metrics() -> Response:
    return Response(generate_latest(), media_type=CONTENT_TYPE_LATEST)


@api.get(
    "/session",
    response_model=SessionView,
    summary="Describe the caller's session and the active policy",
    description="Returns tenant, caller, role, the action catalog with base tiers, the rule list and TTLs.",
)
async def session(request: Request, principal: Principal = Depends(current_principal)) -> SessionView:
    settings = request.app.state.settings
    return SessionView(
        tenant_id=principal.tenant_id,
        caller_id=principal.caller_id,
        role=principal.role,
        provider=request.app.state.provider.name,
        policy_version=settings.policy_version,
        fault_injection=settings.fixture_faults_enabled,
        catalog={name: tier.value for name, tier in ACTION_CATALOG.items()},
        rules=[{"rule_id": rule.rule_id, "description": rule.description} for rule in RULES],
        ttl_seconds={tier.value: ttl_seconds(tier, settings) or 0
                     for tier in (RiskTier.MEDIUM, RiskTier.HIGH, RiskTier.CRITICAL)},
    )
