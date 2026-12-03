"""Amount thresholds for transfers. Boundaries are inclusive: 100000 cents is HIGH, 1000000 is CRITICAL."""
from __future__ import annotations

from app.risk.base import ActionInput, RiskTier, RuleVerdict

HIGH_CENTS = 100_000
CRITICAL_CENTS = 1_000_000


class FinancialThresholdRule:
    rule_id = "financial_threshold"
    description = "Transfers of 1,000.00 or more are HIGH; 10,000.00 or more are CRITICAL."

    def evaluate(self, action: ActionInput) -> RuleVerdict | None:
        if action.action_type != "transfer_funds":
            return None
        amount = action.payload.get("amount_cents")
        if type(amount) is not int or amount <= 0:  # bool is rejected because type() is exact
            return RuleVerdict(self.rule_id, RiskTier.BLOCKED, "INVALID_AMOUNT")
        if amount >= CRITICAL_CENTS:
            return RuleVerdict(self.rule_id, RiskTier.CRITICAL, "AMOUNT_CRITICAL")
        if amount >= HIGH_CENTS:
            return RuleVerdict(self.rule_id, RiskTier.HIGH, "AMOUNT_HIGH")
        return None


RULE = FinancialThresholdRule()
