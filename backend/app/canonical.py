"""Canonical JSON and payload hashing. An approval is bound to this digest, so any byte change breaks it."""
from __future__ import annotations

import hashlib
import json
from typing import Any


def canonical_json(value: Any) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False)


def payload_hash(action_type: str, payload: dict[str, Any]) -> str:
    """SHA-256 over action type and payload. The action type is included so a type swap also invalidates."""
    body = canonical_json({"action_type": action_type, "payload": payload})
    return hashlib.sha256(body.encode("utf-8")).hexdigest()
