"""
Application configuration loaded from environment variables.
"""

import os
import warnings
from functools import lru_cache

from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    # Database
    database_url: str = "postgresql+asyncpg://postgres:postgres@localhost:5432/glyco_predictor"

    # JWT
    jwt_secret_key: str = "your-super-secret-key-change-in-production"
    jwt_algorithm: str = "HS256"
    jwt_access_token_expire_minutes: int = 1440  # 24 hours

    # Model — v4d checkpoint (trained on dirty data, evaluated on cleaned test set)
    # Set MODEL_PATH env var to override
    model_path: str = "ml/models/best_model.pt"

    class Config:
        env_file = ".env"
        env_file_encoding = "utf-8"


@lru_cache()
def get_settings() -> Settings:
    s = Settings()
    if s.jwt_secret_key == "your-super-secret-key-change-in-production":
        warnings.warn(
            "Using default JWT secret key. Set JWT_SECRET_KEY env var in production!",
            stacklevel=2,
        )
    return s
