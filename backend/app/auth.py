"""API key to principal mapping. Tenant and caller identity come only from the key, never the body."""
from __future__ import annotations

import json
from dataclasses import dataclass

from app.errors import AppError

ROLES = frozenset({"requester", "approver", "senior_approver", "auditor"})
MIN_KEY_LENGTH = 32


@dataclass(frozen=True)
class Principal:
    tenant_id: str
    caller_id: str
    role: str


def load_principals(raw: str) -> dict[str, Principal]:
    data = json.loads(raw or "{}")
    principals: dict[str, Principal] = {}
    for key, value in data.items():
        if len(key) < MIN_KEY_LENGTH:
            raise ValueError(f"AUTH_KEYS entries must be at least {MIN_KEY_LENGTH} characters")
        if value["role"] not in ROLES:
            raise ValueError(f"unknown role {value['role']!r}")
        principals[key] = Principal(value["tenant_id"], value["caller_id"], value["role"])
    return principals


def require_role(principal: Principal, *roles: str) -> None:
    if principal.role not in roles:
        raise AppError(403, "FORBIDDEN", f"Role '{principal.role}' may not perform this action.")
