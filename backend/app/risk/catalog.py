"""Known action types and their base tier. Anything not listed here is blocked by default."""
from __future__ import annotations

from app.risk.base import RiskTier

ACTION_CATALOG: dict[str, RiskTier] = {
    "read_report": RiskTier.LOW,
    "send_email": RiskTier.MEDIUM,
    "publish_content": RiskTier.MEDIUM,
    "transfer_funds": RiskTier.MEDIUM,
    "delete_records": RiskTier.HIGH,
    "grant_access": RiskTier.HIGH,
}


def base_tier(action_type: str) -> RiskTier:
    return ACTION_CATALOG.get(action_type, RiskTier.BLOCKED)
