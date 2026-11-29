"""Validated environment configuration. Secrets never enter response models."""
import json
import os
from pathlib import Path

from dotenv import load_dotenv
from pydantic import BaseModel, Field, SecretStr

load_dotenv(Path(__file__).resolve().parents[2] / ".env")


class Settings(BaseModel):
    database_url: SecretStr = SecretStr("")
    api_tokens: dict[str, SecretStr] = Field(default_factory=dict)
    cors_origins: list[str] = ["http://localhost:3000", "http://127.0.0.1:3000"]
    pool_size: int = Field(default=10, ge=4, le=50)
    db_timeout_seconds: int = Field(default=10, ge=1, le=60)
    llm_timeout_seconds: float = Field(default=45, gt=0, le=180)
    tool_timeout_seconds: float = Field(default=20, gt=0, le=120)
    workflow_timeout_seconds: float = Field(default=180, gt=0, le=600)
    retry_attempts: int = Field(default=3, ge=1, le=5)
    retry_base_seconds: float = Field(default=0.5, ge=0, le=10)
    recursion_limit: int = Field(default=24, ge=8, le=64)
    max_request_bytes: int = Field(default=16384, ge=1024, le=1048576)
    rate_limit_per_minute: int = Field(default=30, ge=1, le=10000)
    model: str = "gemini-3.1-flash-lite"

    @classmethod
    def from_env(cls):
        values = {}
        for name in cls.model_fields:
            value = os.getenv(name.upper())
            if value is not None:
                values[name] = json.loads(value) if name in {"api_tokens", "cors_origins"} else value
        values["model"] = os.getenv("GEMINI_MODEL", "gemini-3.1-flash-lite")
        return cls.model_validate(values)

    def validate_server(self):
        if not self.database_url.get_secret_value():
            raise RuntimeError("DATABASE_URL is required for persistent checkpointing")
        if not self.api_tokens or any(len(token.get_secret_value()) < 32 for token in self.api_tokens.values()):
            raise RuntimeError("API_TOKENS must map user IDs to distinct tokens of at least 32 characters")
        if len({token.get_secret_value() for token in self.api_tokens.values()}) != len(self.api_tokens):
            raise RuntimeError("API_TOKENS must contain distinct tokens")
        if "*" in self.cors_origins:
            raise RuntimeError("CORS_ORIGINS must contain explicit origins")
