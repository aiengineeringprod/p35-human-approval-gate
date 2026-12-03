"""P35 Human Approval Gate API.

Risk-tiered approvals bound to payload hashes, with expiry, escalation and separation of duties.
Interactive docs: /docs. Raw spec: /openapi.json.
"""
from __future__ import annotations

import re
import time
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Any
from uuid import uuid4

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.config import Settings, get_settings
from app.db import create_engine_for, create_schema
from app.errors import AppError
from app.executor import FixtureActionExecutor
from app.gate.service import ApprovalGate
from app.gate.sql_repo import SqlApprovalRepository
from app.providers import get_provider
from app.routers import actions, code, system
from app.telemetry import REQUEST_LATENCY, setup_tracing

REQUEST_ID_PATTERN = re.compile(r"^[A-Za-z0-9._-]{8,64}$")

TAGS = [
    {"name": "Approval gate", "description": "Submit, review, approve, deny, escalate, execute and audit actions."},
    {"name": "Session", "description": "Caller identity, policy version and the action catalog."},
    {"name": "Knowledge base", "description": "Allowlisted source for the Code Explained tab."},
    {"name": "Operations", "description": "Liveness, readiness and Prometheus metrics."},
]

DESCRIPTION = """
A human approval gate for agent actions.

* **Risk tiers** come from an action catalog plus rules. LOW executes automatically, MEDIUM, HIGH and
  CRITICAL need a human, BLOCKED is denied by default.
* **Payload binding:** an approval records the SHA-256 of the exact payload. Changing the payload revokes it.
* **Separation of duties:** a requester can never approve or deny their own request.
* **Expiry and escalation:** approvals lapse after a tier-specific TTL. Escalated requests need a senior approver.
* **Authentication:** send `X-API-Key`. The key maps to tenant, caller and role. The body cannot set identity.
"""

ERROR_CODES = {401: "UNAUTHENTICATED", 403: "FORBIDDEN", 404: "NOT_FOUND", 405: "METHOD_NOT_ALLOWED"}


def _envelope(request: Request, status: int, code: str, message: str) -> JSONResponse:
    return JSONResponse(
        status_code=status,
        content={"error": {"code": code, "message": message},
                 "request_id": getattr(request.state, "request_id", uuid4().hex)},
    )


def _build_gate(app: FastAPI) -> ApprovalGate:
    kwargs: dict[str, Any] = {"repo": app.state.repo, "executor": app.state.executor, "settings": app.state.settings}
    if app.state.clock is not None:
        kwargs["clock"] = app.state.clock
    return ApprovalGate(**kwargs)


def create_app(settings: Settings | None = None, *, repo: Any = None, clock: Any = None) -> FastAPI:
    """Build the app. Tests pass an in-memory repo and a fake clock; production builds the SQL repo at startup."""
    settings = settings or get_settings()

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        engine = None
        if app.state.repo is None:
            engine = create_engine_for(settings.database_url)
            await create_schema(engine)
            app.state.repo = SqlApprovalRepository(engine)
            app.state.gate = _build_gate(app)
        yield
        if engine is not None:
            await engine.dispose()

    app = FastAPI(
        title="P35 Human Approval Gate",
        version="1.0.0",
        description=DESCRIPTION,
        openapi_tags=TAGS,
        lifespan=lifespan,
    )
    app.state.settings = settings
    app.state.principals = settings.principals()
    app.state.executor = FixtureActionExecutor()
    app.state.provider = get_provider(settings)
    app.state.repo = repo
    app.state.clock = clock
    app.state.gate = _build_gate(app) if repo is not None else None
    setup_tracing(settings.otel_exporter_otlp_endpoint, settings.service_name)

    @app.middleware("http")
    async def request_context(request: Request, call_next):  # type: ignore[no-untyped-def]
        incoming = request.headers.get("x-request-id", "")
        request.state.request_id = incoming if REQUEST_ID_PATTERN.match(incoming) else uuid4().hex
        started = time.perf_counter()
        response = await call_next(request)
        route = request.scope.get("route")
        REQUEST_LATENCY.labels(request.method, getattr(route, "path", "unmatched"), str(response.status_code)).observe(
            time.perf_counter() - started
        )
        response.headers["X-Request-ID"] = request.state.request_id
        return response

    @app.exception_handler(AppError)
    async def app_error(request: Request, exc: AppError) -> JSONResponse:
        return _envelope(request, exc.status_code, exc.code, exc.message)

    @app.exception_handler(RequestValidationError)
    async def validation_error(request: Request, exc: RequestValidationError) -> JSONResponse:
        first = exc.errors()[0] if exc.errors() else {"msg": "invalid request"}
        location = ".".join(str(part) for part in first.get("loc", []) if part != "body")
        return _envelope(request, 422, "VALIDATION_ERROR", f"{location or 'request'}: {first.get('msg')}")

    @app.exception_handler(StarletteHTTPException)
    async def http_error(request: Request, exc: StarletteHTTPException) -> JSONResponse:
        return _envelope(request, exc.status_code, ERROR_CODES.get(exc.status_code, "HTTP_ERROR"), str(exc.detail))

    app.include_router(system.ops)
    app.include_router(system.api)
    app.include_router(actions.router)
    app.include_router(code.router)
    return app


app = create_app()
