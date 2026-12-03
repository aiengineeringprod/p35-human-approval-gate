"""Email to a domain outside the allowlist is HIGH risk: data leaves the organisation."""
from __future__ import annotations

from app.risk.base import ActionInput, RiskTier, RuleVerdict

ALLOWED_DOMAINS = frozenset({"example.com", "learning-lab.test"})


class ExternalRecipientRule:
    rule_id = "external_recipient"
    description = "Recipients outside the allowed domains raise the tier to HIGH."

    def evaluate(self, action: ActionInput) -> RuleVerdict | None:
        if action.action_type != "send_email":
            return None
        recipients = action.payload.get("to")
        if (
            not isinstance(recipients, list)
            or not recipients
            or not all(isinstance(item, str) and "@" in item for item in recipients)
        ):
            return RuleVerdict(self.rule_id, RiskTier.BLOCKED, "INVALID_RECIPIENTS")
        domains = {item.rsplit("@", 1)[1].lower() for item in recipients}
        if domains - ALLOWED_DOMAINS:
            return RuleVerdict(self.rule_id, RiskTier.HIGH, "EXTERNAL_RECIPIENT")
        return None


RULE = ExternalRecipientRule()
