"""Creation: routes a classified action to auto-approval, human approval or a block."""
from __future__ import annotations

from app.gate.states import GateStatus
from app.risk.base import RiskTier


def route_for(tier: RiskTier) -> tuple[str, GateStatus]:
    if tier == RiskTier.BLOCKED:
        return "blocked", GateStatus.BLOCKED
    if tier == RiskTier.LOW:
        return "auto", GateStatus.APPROVED
    return "approval", GateStatus.PENDING_APPROVAL
