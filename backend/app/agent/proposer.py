"""Turns a task into an action proposal. Invalid model output is rejected before the gate sees it."""
from __future__ import annotations

import json

from pydantic import ValidationError

from app.contracts import ActionProposal
from app.errors import AppError
from app.providers.base import JsonChatProvider


async def propose_action(provider: JsonChatProvider, task: str) -> ActionProposal:
    raw = await provider.complete_json(task=task)
    try:
        data = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise AppError(422, "PROPOSAL_INVALID", "Model output was not valid JSON.") from exc
    if not isinstance(data, dict):
        raise AppError(422, "PROPOSAL_INVALID", "Model output must be a JSON object.")
    try:
        return ActionProposal.model_validate(data)
    except ValidationError as exc:
        raise AppError(422, "PROPOSAL_INVALID", "Model output failed the ActionProposal schema.") from exc
