import json

import pytest

from app.agent.proposer import propose_action
from app.contracts import ActionProposal
from app.errors import AppError
from app.providers.fixture import FixtureProvider


class StaticProvider:
    name = "fixture"

    def __init__(self, raw: str) -> None:
        self.raw = raw

    async def complete_json(self, *, task: str) -> str:
        return self.raw


def valid(**overrides):
    data = {"action_type": "send_email", "purpose": "status update", "payload": {"to": ["ops@example.com"]},
            "rationale": "fixture"}
    data.update(overrides)
    return json.dumps(data)


async def test_fixture_proposal_for_transfer_is_schema_valid():
    proposal = await propose_action(FixtureProvider(), "Transfer 1500 dollars to vendor 7781")
    assert proposal.action_type == "transfer_funds"
    assert proposal.payload["amount_cents"] == 150000


async def test_unmatched_task_becomes_unknown_type_that_the_gate_will_block():
    proposal = await propose_action(FixtureProvider(), "Please juggle the quarterly widgets")
    assert proposal.action_type == "unclassified_action"


@pytest.mark.parametrize(
    "raw",
    [
        valid(risk_tier="low"),  # model may not set the tier
        valid(approved=True),  # model may not claim approval
        valid(approver_id="ceo"),  # model may not name an approver
        valid(action_type="Transfer Funds"),  # pattern is lowercase snake case
        valid(action_type="ab"),  # too short
    ],
)
async def test_model_output_with_forbidden_or_malformed_fields_is_rejected(raw):
    with pytest.raises(AppError) as info:
        await propose_action(StaticProvider(raw), "anything at all")
    assert info.value.status_code == 422 and info.value.code == "PROPOSAL_INVALID"


async def test_non_json_output_is_rejected():
    with pytest.raises(AppError):
        await propose_action(StaticProvider("sure! here is the action"), "anything at all")


async def test_json_array_is_rejected():
    with pytest.raises(AppError):
        await propose_action(StaticProvider("[1,2,3]"), "anything at all")


def test_proposal_model_forbids_extra_keys():
    with pytest.raises(ValueError):
        ActionProposal.model_validate({"action_type": "send_email", "purpose": "status update",
                                       "payload": {}, "rationale": "x", "tenant_id": "other"})
