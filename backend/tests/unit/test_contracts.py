import json

import pytest
from pydantic import ValidationError

from app.contracts import MAX_PAYLOAD_BYTES, ActionIn, DecisionIn, ExecuteIn


def base(**extra):
    return {"purpose": "Pay vendor invoice 4411", "action_type": "transfer_funds", "payload": {"a": 1}, **extra}


def test_body_cannot_set_tenant_or_caller():
    with pytest.raises(ValidationError):
        ActionIn(**base(tenant_id="other-tenant"))
    with pytest.raises(ValidationError):
        ActionIn(**base(requester_id="someone-else"))


@pytest.mark.parametrize("bad_type", ["Transfer", "ab", "transfer-funds", "1transfer", "a" * 41])
def test_action_type_pattern_rejects_bad_names(bad_type):
    with pytest.raises(ValidationError):
        ActionIn(**base(action_type=bad_type))


def test_action_type_accepts_minimum_length():
    assert ActionIn(**base(action_type="pay")).action_type == "pay"


def test_purpose_length_boundaries():
    with pytest.raises(ValidationError):
        ActionIn(**base(purpose="abcd"))
    assert ActionIn(**base(purpose="abcde")).purpose == "abcde"


def _padded(size: int) -> dict:
    # {"x": "<a*k>"} has 9 + k bytes in canonical JSON with no spaces trimmed.
    return {"x": "a" * (size - 9)}


def test_payload_size_boundary_is_inclusive():
    assert len(json.dumps(_padded(MAX_PAYLOAD_BYTES), ensure_ascii=False)) == MAX_PAYLOAD_BYTES
    ActionIn(**base(payload=_padded(MAX_PAYLOAD_BYTES)))
    with pytest.raises(ValidationError):
        ActionIn(**base(payload=_padded(MAX_PAYLOAD_BYTES + 1)))


def test_deadline_must_be_positive_and_bounded():
    with pytest.raises(ValidationError):
        ActionIn(**base(deadline_seconds=0))
    with pytest.raises(ValidationError):
        ActionIn(**base(deadline_seconds=61))


def test_decision_hash_must_be_64_lowercase_hex():
    DecisionIn(payload_hash="a" * 64)
    with pytest.raises(ValidationError):
        DecisionIn(payload_hash="A" * 64)
    with pytest.raises(ValidationError):
        DecisionIn(payload_hash="a" * 63)


def test_execute_simulation_is_a_closed_set():
    with pytest.raises(ValidationError):
        ExecuteIn(payload={}, simulate="explode")
