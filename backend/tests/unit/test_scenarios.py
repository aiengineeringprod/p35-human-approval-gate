"""Regression replay of eval/scenarios.v1.json through the risk engine.

The dataset is found through P35_SCENARIOS (Compose mounts it at /eval) or the repository layout.
If it is not present (for example, a bare backend image), the test is skipped rather than failing.
"""
import json
import os
from pathlib import Path

import pytest

from app.risk.base import ActionInput
from app.risk.engine import evaluate

_default = Path(__file__).resolve().parents[3] / "eval" / "scenarios.v1.json"
SCENARIOS = Path(os.environ.get("P35_SCENARIOS", str(_default)))


def _cases():
    if not SCENARIOS.exists():
        return []
    return json.loads(SCENARIOS.read_text())["cases"]


@pytest.mark.parametrize("case", _cases(), ids=lambda c: c["id"])
def test_regression_case(case):
    decision = evaluate(ActionInput(case["action_type"], case["payload"]), "risk-policy-v1")
    assert decision.tier.value == case["expect"]["tier"]
    assert list(decision.rule_codes) == case["expect"]["codes"]


def test_dataset_is_present_when_running_from_the_repository():
    if not _default.exists():
        pytest.skip("dataset not mounted in this image")
    assert len(_cases()) >= 20
