"""Personal data in the message body or subject. Scans only those fields, not recipient lists."""
from __future__ import annotations

import re

from app.risk.base import ActionInput, RiskTier, RuleVerdict

EMAIL = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
SSN = re.compile(r"\b\d{3}-\d{2}-\d{4}\b")
CARD = re.compile(r"\b(?:\d[ -]?){13,16}\b")
SCANNED_FIELDS = ("subject", "body")
PII_ACTIONS = frozenset({"send_email", "publish_content"})


class PiiContentRule:
    rule_id = "pii_content"
    description = "Email addresses, SSNs or card-like numbers in subject or body raise the tier."

    def evaluate(self, action: ActionInput) -> RuleVerdict | None:
        if action.action_type not in PII_ACTIONS:
            return None
        text = " ".join(str(action.payload.get(field, "")) for field in SCANNED_FIELDS)
        if not (EMAIL.search(text) or SSN.search(text) or CARD.search(text)):
            return None
        if action.action_type == "publish_content":
            return RuleVerdict(self.rule_id, RiskTier.HIGH, "PII_IN_PUBLIC_CONTENT")
        return RuleVerdict(self.rule_id, RiskTier.MEDIUM, "PII_IN_MESSAGE")


RULE = PiiContentRule()
