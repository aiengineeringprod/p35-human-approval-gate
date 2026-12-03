"""Aggregates the catalog base tier and every rule verdict. The result is the highest tier."""
from __future__ import annotations

from dataclasses import dataclass

from app.config import Settings
from app.risk.base import ActionInput, RiskTier, highest
from app.risk.catalog import base_tier
from app.risk.rules import RULES


@dataclass(frozen=True)
class RiskDecision:
    tier: RiskTier
    rule_ids: tuple[str, ...]
    rule_codes: tuple[str, ...]
    policy_version: str


def evaluate(action: ActionInput, policy_version: str) -> RiskDecision:
    tier = base_tier(action.action_type)
    verdicts = [verdict for rule in RULES if (verdict := rule.evaluate(action)) is not None]
    for verdict in verdicts:
        tier = highest(tier, verdict.tier)
    return RiskDecision(
        tier=tier,
        rule_ids=tuple(v.rule_id for v in verdicts),
        rule_codes=tuple(v.code for v in verdicts),
        policy_version=policy_version,
    )


def ttl_seconds(tier: RiskTier, settings: Settings) -> int | None:
    """How long an approval stays valid. LOW needs no approval and BLOCKED is never approved."""
    return {
        RiskTier.MEDIUM: settings.ttl_medium_seconds,
        RiskTier.HIGH: settings.ttl_high_seconds,
        RiskTier.CRITICAL: settings.ttl_critical_seconds,
    }.get(tier)
