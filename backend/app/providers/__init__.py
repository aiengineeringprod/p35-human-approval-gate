"""Model provider selection. Fixture mode is the default and makes no network calls."""
from __future__ import annotations

from app.config import Settings
from app.providers.base import JsonChatProvider


def get_provider(settings: Settings) -> JsonChatProvider:
    if settings.model_provider == "azure":
        from app.providers.azure_chat import AzureJsonChat

        return AzureJsonChat(settings)
    from app.providers.fixture import FixtureProvider

    return FixtureProvider()
