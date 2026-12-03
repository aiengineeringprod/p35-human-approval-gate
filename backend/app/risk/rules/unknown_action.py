"""Default deny: an action type missing from the catalog is blocked, never queued for approval."""
from __future__ import annotations

from app.risk.base import ActionInput, RiskTier, RuleVerdict
from app.risk.catalog import ACTION_CATALOG


class UnknownActionRule:
    rule_id = "unknown_action"
    description = "Action types outside the catalog are blocked by default."

    def evaluate(self, action: ActionInput) -> RuleVerdict | None:
        if action.action_type in ACTION_CATALOG:
            return None
        return RuleVerdict(self.rule_id, RiskTier.BLOCKED, "UNKNOWN_ACTION_TYPE")


RULE = UnknownActionRule()
