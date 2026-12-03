from app.config import Settings
from app.risk.base import ActionInput, RiskTier
from app.risk.engine import evaluate, ttl_seconds


def test_read_only_action_is_low_and_unflagged():
    decision = evaluate(ActionInput("read_report", {"report": "weekly"}), "v1")
    assert decision.tier == RiskTier.LOW and decision.rule_codes == ()


def test_highest_verdict_wins_over_catalog_base_tier():
    decision = evaluate(ActionInput("delete_records", {"scope": "all"}), "v1")
    assert decision.tier == RiskTier.CRITICAL
    assert decision.rule_codes == ("BROAD_SCOPE",)


def test_unknown_action_is_blocked_by_default():
    decision = evaluate(ActionInput("format_disk", {}), "v1")
    assert decision.tier == RiskTier.BLOCKED
    assert "UNKNOWN_ACTION_TYPE" in decision.rule_codes


def test_mid_amount_transfer_is_high():
    assert evaluate(ActionInput("transfer_funds", {"amount_cents": 250000}), "v1").tier == RiskTier.HIGH


def test_policy_version_is_recorded_in_decision():
    assert evaluate(ActionInput("read_report", {}), "risk-policy-v9").policy_version == "risk-policy-v9"


def test_ttl_is_tier_specific_and_absent_for_low_and_blocked():
    s = Settings(auth_keys="{}")
    assert ttl_seconds(RiskTier.LOW, s) is None
    assert ttl_seconds(RiskTier.BLOCKED, s) is None
    assert ttl_seconds(RiskTier.MEDIUM, s) > ttl_seconds(RiskTier.HIGH, s) > ttl_seconds(RiskTier.CRITICAL, s)
