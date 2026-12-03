"""Destructive or privilege-changing actions with a broad scope are CRITICAL."""
from __future__ import annotations

from app.risk.base import ActionInput, RiskTier, RuleVerdict

DESTRUCTIVE = frozenset({"delete_records", "grant_access"})
BROAD_SCOPES = frozenset({"all", "*"})


class DestructiveScopeRule:
    rule_id = "destructive_scope"
    description = "Delete or grant actions with scope 'all' or '*' are CRITICAL."

    def evaluate(self, action: ActionInput) -> RuleVerdict | None:
        if action.action_type not in DESTRUCTIVE:
            return None
        scope = action.payload.get("scope")
        if isinstance(scope, str) and scope.strip().lower() in BROAD_SCOPES:
            return RuleVerdict(self.rule_id, RiskTier.CRITICAL, "BROAD_SCOPE")
        return None


RULE = DestructiveScopeRule()
