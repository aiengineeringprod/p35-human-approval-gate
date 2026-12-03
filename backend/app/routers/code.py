"""Code Explained: serves an allowlisted set of this project's own modules. Nothing else is readable."""
from __future__ import annotations

from pathlib import Path

from fastapi import APIRouter, Depends

from app.auth import Principal
from app.deps import current_principal
from app.errors import AppError

router = APIRouter(prefix="/api/v1", tags=["Knowledge base"])
APP_ROOT = Path(__file__).resolve().parent.parent
ALLOWLIST: dict[str, str] = {
    "api": "main.py",
    "routes": "routers/actions.py",
    "service": "gate/service.py",
    "state-machine": "gate/states.py",
    "guards": "gate/guards.py",
    "approve": "gate/transitions/approve.py",
    "deny": "gate/transitions/deny.py",
    "escalate": "gate/transitions/escalate.py",
    "execute": "gate/transitions/execute.py",
    "expire": "gate/transitions/expire.py",
    "revoke": "gate/transitions/revoke.py",
    "submit": "gate/transitions/submit.py",
    "rules-engine": "risk/engine.py",
    "rule-financial": "risk/rules/financial_threshold.py",
    "rule-destructive": "risk/rules/destructive_scope.py",
    "rule-external": "risk/rules/external_recipient.py",
    "canonical": "canonical.py",
    "executor": "executor.py",
    "store-sql": "gate/sql_repo.py",
    "proposer": "agent/proposer.py",
}
MAX_BYTES = 60_000


@router.get(
    "/code/{slug}",
    summary="Read one allowlisted source module",
    description="Returns the source of a module named in the Code Explained tab. Unknown slugs return 404.",
)
async def read_code(slug: str, _: Principal = Depends(current_principal)) -> dict[str, str]:
    relative = ALLOWLIST.get(slug)
    if relative is None:
        raise AppError(404, "NOT_FOUND", "That module is not on the Code Explained allowlist.")
    text = (APP_ROOT / relative).read_text(encoding="utf-8")[:MAX_BYTES]
    return {"slug": slug, "path": f"backend/app/{relative}", "source": text}
