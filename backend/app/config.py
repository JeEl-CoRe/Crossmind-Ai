"""Centralized offline-first configuration for Contradiction Hunter (FOR07)."""

from __future__ import annotations

import os
from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

ROOT_DIR = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=str(ROOT_DIR / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # Local OpenAI-compatible LLM server (mlx_lm.server / Ollama / vLLM)
    llm_base_url: str = "http://127.0.0.1:8080/v1"
    llm_model: str = "mlx-community/Qwen2.5-7B-Instruct-4bit"
    llm_api_key: str = "local-not-used"
    adapter_path: str = "training/adapters/for07-v2"
    adapter_version: str = "for07-v2"

    # Local offline models
    models_dir: str = "./models"
    embed_model: str = "BAAI/bge-small-en-v1.5"
    nli_model: str = "cross-encoder/nli-deberta-v3-small"

    # Air-gapped & telemetry flags
    hf_hub_offline: int = 1
    transformers_offline: int = 1
    anonymized_telemetry: bool = False

    # Storage (SQLite+Chroma in dev; Postgres+pgvector in prod)
    database_url: str = "sqlite:///./storage/hunter.db"
    auth_database_url: str = "sqlite:///./storage/auth.db"
    chroma_dir: str = "./storage/chroma"

    # Security
    environment: str = "development"
    jwt_secret: str = "dev-only-change-me-in-production-32bytes"
    jwt_expire_minutes: int = 480

    def validate_security(self) -> None:
        if self.environment.lower() == "production" and (
            not self.jwt_secret
            or self.jwt_secret in ("change-me-in-production", "dev-only-change-me-in-production-32bytes")
            or len(self.jwt_secret) < 32
        ):
            raise RuntimeError(
                "Refusing to start in production with weak or default JWT_SECRET. "
                "Set a strong random JWT_SECRET (>= 32 chars) in .env."
            )

    def resolve_path(self, raw: str) -> Path:
        p = Path(raw)
        return p if p.is_absolute() else (ROOT_DIR / p).resolve()

    def resolve_local_model(self, repo_id: str) -> str:
        """Prefer locally downloaded snapshot in models/ for air-gapped operation."""
        candidate = self.resolve_path(self.models_dir) / repo_id.replace("/", "__")
        if candidate.exists():
            return str(candidate)
        return repo_id

    @property
    def embed_model_path(self) -> str:
        return self.resolve_local_model(self.embed_model)

    @property
    def nli_model_path(self) -> str:
        return self.resolve_local_model(self.nli_model)

    @property
    def chroma_path(self) -> Path:
        return self.resolve_path(self.chroma_dir)

    def apply_offline_env(self) -> None:
        if self.hf_hub_offline:
            os.environ.setdefault("HF_HUB_OFFLINE", "1")
        if self.transformers_offline:
            os.environ.setdefault("TRANSFORMERS_OFFLINE", "1")
        os.environ.setdefault("ANONYMIZED_TELEMETRY", "False")
        os.environ.setdefault("TOKENIZERS_PARALLELISM", "false")


def pick_torch_device() -> str:
    """Select CUDA, Apple Silicon MPS, or CPU automatically."""
    import torch

    if torch.cuda.is_available():
        return "cuda"
    if torch.backends.mps.is_available():
        return "mps"
    return "cpu"


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    settings = Settings()
    settings.apply_offline_env()
    return settings
