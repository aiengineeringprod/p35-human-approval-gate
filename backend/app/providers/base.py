from __future__ import annotations

from typing import Protocol


class JsonChatProvider(Protocol):
    name: str

    async def complete_json(self, *, task: str) -> str:
        """Return the model's raw JSON text. The caller validates it before use."""
        ...
