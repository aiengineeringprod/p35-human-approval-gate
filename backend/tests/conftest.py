from __future__ import annotations

import os
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from tests.helpers import FakeClock  # noqa: E402


@pytest.fixture
def clock() -> FakeClock:
    return FakeClock()


@pytest.fixture
def test_database_url() -> str:
    url = os.environ.get("TEST_DATABASE_URL", "")
    if "p35_test" not in url:
        import pytest as _pytest

        _pytest.skip("TEST_DATABASE_URL (database name containing p35_test) is not set")
    return url
