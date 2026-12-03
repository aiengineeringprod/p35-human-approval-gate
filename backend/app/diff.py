"""Structural payload diff shown to reviewers: added, removed and changed leaf paths."""
from __future__ import annotations

from typing import Any


def _flatten(value: Any, prefix: str, out: dict[str, Any]) -> dict[str, Any]:
    if isinstance(value, dict):
        if not value and prefix:
            out[prefix] = {}
        for key in sorted(value):
            _flatten(value[key], f"{prefix}.{key}" if prefix else str(key), out)
    elif isinstance(value, list):
        if not value and prefix:
            out[prefix] = []
        for index, item in enumerate(value):
            _flatten(item, f"{prefix}[{index}]", out)
    else:
        out[prefix] = value
    return out


def diff_payloads(before: dict[str, Any], after: dict[str, Any]) -> list[dict[str, Any]]:
    left = _flatten(before, "", {})
    right = _flatten(after, "", {})
    changes: list[dict[str, Any]] = []
    for path in sorted(set(left) | set(right)):
        if path not in right:
            changes.append({"path": path, "change": "removed", "before": left[path], "after": None})
        elif path not in left:
            changes.append({"path": path, "change": "added", "before": None, "after": right[path]})
        elif left[path] != right[path]:
            changes.append({"path": path, "change": "changed", "before": left[path], "after": right[path]})
    return changes
