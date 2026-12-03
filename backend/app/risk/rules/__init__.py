"""Risk rules, one module each. RULES is evaluated in order; the highest verdict wins."""
from app.risk.rules.destructive_scope import RULE as destructive_scope
from app.risk.rules.external_recipient import RULE as external_recipient
from app.risk.rules.financial_threshold import RULE as financial_threshold
from app.risk.rules.pii_content import RULE as pii_content
from app.risk.rules.unknown_action import RULE as unknown_action

RULES = (unknown_action, financial_threshold, external_recipient, pii_content, destructive_scope)
