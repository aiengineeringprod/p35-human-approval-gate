"""Shared fixtures and builders. Keys are test-only values (at least 32 characters each)."""
from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from app.auth import Principal
from app.config import Settings
from app.contracts import ActionIn
from app.executor import FixtureActionExecutor
from app.gate.repository import MemoryApprovalRepository
from app.gate.service import ApprovalGate

_RAW = {
    "K-REQ-AGENT-1": {"tenant_id": "t1", "caller_id": "agent-1", "role": "requester"},
    "K-REQ-AGENT-2": {"tenant_id": "t1", "caller_id": "agent-2", "role": "requester"},
    "K-APPROVER-1": {"tenant_id": "t1", "caller_id": "approver-1", "role": "approver"},
    "K-APPROVER-2": {"tenant_id": "t1", "caller_id": "approver-2", "role": "approver"},
    "K-SENIOR-1": {"tenant_id": "t1", "caller_id": "senior-1", "role": "senior_approver"},
    "K-AUDITOR-1": {"tenant_id": "t1", "caller_id": "auditor-1", "role": "auditor"},
    # One person holding two keys: the self-approval test needs the same caller in two roles.
    "K-ALICE-REQ": {"tenant_id": "t1", "caller_id": "alice", "role": "requester"},
    "K-ALICE-APP": {"tenant_id": "t1", "caller_id": "alice", "role": "approver"},
    "K-OTHER-REQ": {"tenant_id": "t2", "caller_id": "other-agent", "role": "requester"},
    "K-OTHER-APP": {"tenant_id": "t2", "caller_id": "other-approver", "role": "approver"},
}


def pad(name: str) -> str:
    """Test keys are named for readability; the app requires at least 32 characters."""
    return name if len(name) >= 32 else name + "-" + "x" * (40 - len(name) - 1)


KEYS = {pad(name): value for name, value in _RAW.items()}


def key_for(name: str) -> str:
    return pad(name)


def principal(name: str) -> Principal:
    data = _RAW[name]
    return Principal(data["tenant_id"], data["caller_id"], data["role"])


def make_settings(**overrides) -> Settings:
    base = {"auth_keys": json.dumps(KEYS), "executor_backoff_seconds": 0.0}
    base.update(overrides)
    return Settings(**base)


class FakeClock:
    def __init__(self, start: datetime | None = None) -> None:
        self.now = start or datetime(2026, 1, 1, 12, 0, tzinfo=UTC)

    def __call__(self) -> datetime:
        return self.now

    def advance(self, seconds: float) -> None:
        self.now = self.now + timedelta(seconds=seconds)


@dataclass
class GateBundle:
    gate: ApprovalGate
    executor: FixtureActionExecutor
    clock: FakeClock
    repo: MemoryApprovalRepository


def build_gate(clock: FakeClock | None = None, **overrides) -> GateBundle:
    clock = clock or FakeClock()
    repo = MemoryApprovalRepository()
    executor = FixtureActionExecutor()
    gate = ApprovalGate(repo=repo, executor=executor, settings=make_settings(**overrides), clock=clock)
    return GateBundle(gate=gate, executor=executor, clock=clock, repo=repo)


TRANSFER = {"amount_cents": 150000, "currency": "USD", "to_account": "acct-7781"}


def transfer_body(amount_cents: int = 150000, **extra) -> ActionIn:
    payload = {**TRANSFER, "amount_cents": amount_cents}
    return ActionIn(purpose="Pay vendor invoice 4411", action_type="transfer_funds", payload=payload, **extra)


def body(action_type: str, payload: dict, **extra) -> ActionIn:
    return ActionIn(purpose="Test action for the gate", action_type=action_type, payload=payload, **extra)
