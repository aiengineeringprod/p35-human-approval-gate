"""Deterministic offline proposer: keyword rules that stand in for a model. No network, no cost."""
from __future__ import annotations

import json
import re


class FixtureProvider:
    name = "fixture"

    async def complete_json(self, *, task: str) -> str:
        text = task.lower()
        amount = re.search(r"(\d[\d,]*)", task)
        dollars = int(amount.group(1).replace(",", "")) if amount else 0
        if "transfer" in text or "pay" in text:
            body = {
                "action_type": "transfer_funds",
                "purpose": task[:200],
                "payload": {"amount_cents": dollars * 100, "currency": "USD", "to_account": "acct-7781"},
                "rationale": "Matched a payment verb and a dollar amount.",
            }
        elif "delete" in text:
            scope = "all" if "all" in text else "selected"
            body = {
                "action_type": "delete_records",
                "purpose": task[:200],
                "payload": {"table": "invoices", "scope": scope},
                "rationale": "Matched a delete verb.",
            }
        elif "grant" in text or "access" in text:
            scope = "all" if "all" in text else "project"
            body = {
                "action_type": "grant_access",
                "purpose": task[:200],
                "payload": {"principal": "user-ops-2", "role": "viewer", "scope": scope},
                "rationale": "Matched an access verb.",
            }
        elif "email" in text or "send" in text:
            body = {
                "action_type": "send_email",
                "purpose": task[:200],
                "payload": {"to": ["ops@example.com"], "subject": "Status update", "body": task[:500]},
                "rationale": "Matched a messaging verb.",
            }
        elif "publish" in text:
            body = {
                "action_type": "publish_content",
                "purpose": task[:200],
                "payload": {"subject": "Weekly note", "body": task[:500]},
                "rationale": "Matched a publish verb.",
            }
        elif "report" in text:
            body = {
                "action_type": "read_report",
                "purpose": task[:200],
                "payload": {"report": "weekly-summary"},
                "rationale": "Matched a report verb.",
            }
        else:
            body = {
                "action_type": "unclassified_action",
                "purpose": task[:200],
                "payload": {"note": task[:300]},
                "rationale": "No fixture rule matched.",
            }
        return json.dumps(body)
