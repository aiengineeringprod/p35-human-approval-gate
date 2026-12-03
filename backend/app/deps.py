"""FastAPI dependencies: authentication and role checks. Authorization happens at the enforcement point."""
from __future__ import annotations

from typing import TYPE_CHECKING

from fastapi import Header, Request

from app.auth import Principal, require_role
from app.errors import AppError

if TYPE_CHECKING:  # avoid an import cycle: the service imports require_role from app.auth
    from app.gate.service import ApprovalGate

__all__ = ["current_principal", "get_gate", "require_role"]


async def current_principal(
    request: Request,
    x_api_key: str | None = Header(default=None, description="Per-caller API key."),
) -> Principal:
    if not x_api_key:
        raise AppError(401, "UNAUTHENTICATED", "Missing X-API-Key header.")
    principal = request.app.state.principals.get(x_api_key)
    if principal is None:
        raise AppError(401, "UNAUTHENTICATED", "Unknown API key.")
    return principal


def get_gate(request: Request) -> ApprovalGate:
    return request.app.state.gate
