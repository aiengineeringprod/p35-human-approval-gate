from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum
from typing import Any, Protocol


class RiskTier(StrEnum):
    LOW = "low"  # auto-approved by policy, then executed
    MEDIUM = "medium"  # one approver, default expiry
    HIGH = "high"  # one approver, short expiry
    CRITICAL = "critical"  # senior approver only, shortest expiry
    BLOCKED = "blocked"  # denied by default, never queued


TIER_RANK: dict[RiskTier, int] = {
    RiskTier.LOW: 0,
    RiskTier.MEDIUM: 1,
    RiskTier.HIGH: 2,
    RiskTier.CRITICAL: 3,
    RiskTier.BLOCKED: 4,
}


def highest(*tiers: RiskTier) -> RiskTier:
    return max(tiers, key=TIER_RANK.__getitem__)


@dataclass(frozen=True)
class ActionInput:
    action_type: str
    payload: dict[str, Any]


@dataclass(frozen=True)
class RuleVerdict:
    rule_id: str
    tier: RiskTier
    code: str


class RiskRule(Protocol):
    rule_id: str
    description: str

    def evaluate(self, action: ActionInput) -> RuleVerdict | None: ...
