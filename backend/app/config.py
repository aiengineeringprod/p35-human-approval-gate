"""Typed settings. Every value can be overridden by an environment variable of the same name."""
from __future__ import annotations

from functools import lru_cache
from typing import Literal

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

from app.auth import Principal, load_principals


class Settings(BaseSettings):
    model_config = SettingsConfigDict(extra="ignore")

    database_url: str = "postgresql+asyncpg://p35:p35@127.0.0.1:55459/p35"
    # JSON object: {"<api key>": {"tenant_id": "...", "caller_id": "...", "role": "..."}}
    auth_keys: str = "{}"
    model_provider: Literal["fixture", "azure"] = "fixture"
    azure_openai_endpoint: str = ""
    azure_openai_chat_deployment: str = ""
    azure_openai_api_version: str = "2024-10-21"
    azure_openai_api_key: str = ""
    otel_exporter_otlp_endpoint: str = ""
    # Fault injection (transient, slow) is a learning-lab feature. Disable it in shared environments.
    fixture_faults_enabled: bool = True
    policy_version: str = "risk-policy-v1"
    max_executor_retries: int = Field(default=2, ge=0, le=5)
    executor_backoff_seconds: float = Field(default=0.05, ge=0, le=5)
    default_deadline_seconds: float = Field(default=5.0, gt=0, le=60)
    ttl_medium_seconds: int = Field(default=1800, ge=10)
    ttl_high_seconds: int = Field(default=600, ge=10)
    ttl_critical_seconds: int = Field(default=300, ge=10)
    service_name: str = "p35-human-approval-gate"

    def principals(self) -> dict[str, Principal]:
        return load_principals(self.auth_keys)


@lru_cache
def get_settings() -> Settings:
    return Settings()
