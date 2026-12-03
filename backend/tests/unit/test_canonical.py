import pytest

from app.canonical import canonical_json, payload_hash
from app.diff import diff_payloads


def test_hash_ignores_key_order():
    a = payload_hash("transfer_funds", {"amount_cents": 1, "to_account": "x"})
    b = payload_hash("transfer_funds", {"to_account": "x", "amount_cents": 1})
    assert a == b


def test_any_payload_byte_change_changes_hash():
    base = payload_hash("transfer_funds", {"amount_cents": 150000, "to_account": "acct-7781"})
    assert base != payload_hash("transfer_funds", {"amount_cents": 150001, "to_account": "acct-7781"})
    assert base != payload_hash("transfer_funds", {"amount_cents": 150000, "to_account": "acct-7782"})


def test_action_type_is_part_of_the_hash():
    payload = {"scope": "row"}
    assert payload_hash("delete_records", payload) != payload_hash("grant_access", payload)


def test_hash_is_64_hex_characters():
    digest = payload_hash("read_report", {"report": "w"})
    assert len(digest) == 64 and int(digest, 16) >= 0


def test_non_finite_numbers_are_rejected():
    with pytest.raises(ValueError):
        canonical_json({"amount": float("nan")})


def test_diff_reports_added_removed_and_changed_paths():
    before = {"amount_cents": 100, "to": ["a@example.com"], "memo": "old"}
    after = {"amount_cents": 200, "to": ["a@example.com", "b@example.com"], "note": "new"}
    changes = {(c["path"], c["change"]) for c in diff_payloads(before, after)}
    assert ("amount_cents", "changed") in changes
    assert ("to[1]", "added") in changes
    assert ("memo", "removed") in changes
    assert ("note", "added") in changes


def test_identical_payloads_have_empty_diff():
    assert diff_payloads({"a": {"b": [1, 2]}}, {"a": {"b": [1, 2]}}) == []
