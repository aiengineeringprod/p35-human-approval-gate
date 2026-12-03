"""One test module per concern; boundaries are inclusive and tested on both sides."""
import pytest

from app.risk.base import ActionInput, RiskTier
from app.risk.rules.destructive_scope import RULE as destructive
from app.risk.rules.external_recipient import RULE as external
from app.risk.rules.financial_threshold import RULE as financial
from app.risk.rules.pii_content import RULE as pii
from app.risk.rules.unknown_action import RULE as unknown


def act(action_type, **payload):
    return ActionInput(action_type, payload)


@pytest.mark.parametrize(
    ("amount", "tier", "code"),
    [
        (99_999, None, None),  # just below HIGH
        (100_000, RiskTier.HIGH, "AMOUNT_HIGH"),  # inclusive boundary
        (999_999, RiskTier.HIGH, "AMOUNT_HIGH"),
        (1_000_000, RiskTier.CRITICAL, "AMOUNT_CRITICAL"),  # inclusive boundary
    ],
)
def test_financial_thresholds_are_inclusive(amount, tier, code):
    verdict = financial.evaluate(act("transfer_funds", amount_cents=amount))
    got = (verdict.tier, verdict.code) if verdict else (None, None)
    assert got == (tier, code)


@pytest.mark.parametrize("bad", [0, -5, True, "100", None, 1.5])
def test_financial_rejects_invalid_amounts(bad):
    verdict = financial.evaluate(act("transfer_funds", amount_cents=bad))
    assert verdict.tier == RiskTier.BLOCKED and verdict.code == "INVALID_AMOUNT"


def test_financial_rule_ignores_other_actions():
    assert financial.evaluate(act("send_email", amount_cents=10**9)) is None


def test_external_recipient_is_high_outside_allowlist():
    verdict = external.evaluate(act("send_email", to=["someone@gmail.com"]))
    assert verdict.tier == RiskTier.HIGH and verdict.code == "EXTERNAL_RECIPIENT"


def test_external_recipient_allows_listed_domain_in_any_case():
    assert external.evaluate(act("send_email", to=["Ops@EXAMPLE.com"])) is None


@pytest.mark.parametrize("to", [[], "ops@example.com", ["not-an-address"], [1]])
def test_external_recipient_blocks_malformed_recipients(to):
    assert external.evaluate(act("send_email", to=to)).tier == RiskTier.BLOCKED


def test_pii_email_in_public_content_is_high():
    verdict = pii.evaluate(act("publish_content", subject="x", body="contact jane.doe@corp.io"))
    assert verdict.tier == RiskTier.HIGH and verdict.code == "PII_IN_PUBLIC_CONTENT"


def test_pii_ssn_in_message_is_medium():
    verdict = pii.evaluate(act("send_email", to=["ops@example.com"], subject="SSN 123-45-6789", body="x"))
    assert verdict.tier == RiskTier.MEDIUM and verdict.code == "PII_IN_MESSAGE"


def test_pii_card_like_number_is_detected():
    assert pii.evaluate(act("publish_content", body="card 4111 1111 1111 1111")) is not None


def test_pii_does_not_scan_recipient_list_alone():
    assert pii.evaluate(act("send_email", to=["ops@example.com"], subject="status", body="all good")) is None


def test_destructive_broad_scope_is_critical_case_insensitive():
    assert destructive.evaluate(act("delete_records", scope=" ALL ")).tier == RiskTier.CRITICAL
    assert destructive.evaluate(act("grant_access", scope="*")).tier == RiskTier.CRITICAL


def test_destructive_narrow_scope_is_not_flagged():
    assert destructive.evaluate(act("delete_records", scope="row")) is None
    assert destructive.evaluate(act("delete_records")) is None


def test_unknown_rule_blocks_only_unknown_actions():
    assert unknown.evaluate(act("transfer_funds")) is None
    verdict = unknown.evaluate(act("drop_database"))
    assert verdict.tier == RiskTier.BLOCKED and verdict.code == "UNKNOWN_ACTION_TYPE"
