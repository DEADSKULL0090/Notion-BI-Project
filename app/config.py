"""
Application configuration management.
Loads settings from environment variables with sensible defaults.
"""

import os
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path
from typing import Optional

from dotenv import load_dotenv

# Load .env from project root
_env_path = Path(__file__).resolve().parent.parent / ".env"
load_dotenv(_env_path, override=True)


@dataclass(frozen=True)
class Settings:
    """Immutable application settings loaded from environment."""

    # Monday.com Configuration
    MONDAY_API_KEY: str = ""
    MONDAY_API_URL: str = "https://api.monday.com/v2"
    MONDAY_API_VERSION: str = "2024-10"

    # Board IDs (must be set after importing CSV data into Monday.com)
    MONDAY_DEALS_BOARD_ID: str = ""
    MONDAY_WORK_ORDERS_BOARD_ID: str = ""

    # Groq Configuration
    GROQ_API_KEY: str = ""
    GROQ_MODEL: str = "meta-llama/llama-4-scout-17b-16e-instruct"
    GROQ_MAX_TOKENS: int = 4096
    GROQ_TEMPERATURE: float = 0.1

    # Application Settings
    APP_NAME: str = "Monday.com BI Agent"
    APP_VERSION: str = "1.0.0"
    DEBUG: bool = False
    LOG_LEVEL: str = "INFO"

    # Cache Settings (in seconds)
    CACHE_TTL: int = 300  # 5 minutes
    CACHE_MAX_SIZE: int = 128

    # Rate Limiting
    MONDAY_RATE_LIMIT_PER_MINUTE: int = 55  # Monday.com allows ~60/min
    API_RATE_LIMIT_PER_MINUTE: int = 30

    # CORS
    ALLOWED_ORIGINS: str = ""

    # CSV Data Paths (fallback when Monday.com boards have incomplete columns)
    CSV_DEALS_PATH: str = ""
    CSV_WORK_ORDERS_PATH: str = ""


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Load settings from environment variables. Cached for performance."""
    return Settings(
        MONDAY_API_KEY=os.getenv("MONDAY_API_KEY", ""),
        MONDAY_API_URL=os.getenv("MONDAY_API_URL", "https://api.monday.com/v2"),
        MONDAY_API_VERSION=os.getenv("MONDAY_API_VERSION", "2024-10"),
        MONDAY_DEALS_BOARD_ID=os.getenv("MONDAY_DEALS_BOARD_ID", ""),
        MONDAY_WORK_ORDERS_BOARD_ID=os.getenv("MONDAY_WORK_ORDERS_BOARD_ID", ""),
        GROQ_API_KEY=os.getenv("GROQ_API_KEY", ""),
        GROQ_MODEL=os.getenv("GROQ_MODEL", "meta-llama/llama-4-scout-17b-16e-instruct"),
        GROQ_MAX_TOKENS=int(os.getenv("GROQ_MAX_TOKENS", "4096")),
        GROQ_TEMPERATURE=float(os.getenv("GROQ_TEMPERATURE", "0.1")),
        APP_NAME=os.getenv("APP_NAME", "Monday.com BI Agent"),
        DEBUG=os.getenv("DEBUG", "false").lower() == "true",
        LOG_LEVEL=os.getenv("LOG_LEVEL", "INFO"),
        CACHE_TTL=int(os.getenv("CACHE_TTL", "300")),
        CACHE_MAX_SIZE=int(os.getenv("CACHE_MAX_SIZE", "128")),
        MONDAY_RATE_LIMIT_PER_MINUTE=int(os.getenv("MONDAY_RATE_LIMIT_PER_MINUTE", "55")),
        API_RATE_LIMIT_PER_MINUTE=int(os.getenv("API_RATE_LIMIT_PER_MINUTE", "30")),
        ALLOWED_ORIGINS=os.getenv("ALLOWED_ORIGINS", "*"),
        CSV_DEALS_PATH=os.getenv("CSV_DEALS_PATH", ""),
        CSV_WORK_ORDERS_PATH=os.getenv("CSV_WORK_ORDERS_PATH", ""),
    )


def validate_settings(settings: Settings) -> list[str]:
    """Validate critical settings. Returns list of error messages."""
    errors = []
    if not settings.MONDAY_API_KEY:
        errors.append("MONDAY_API_KEY is required")
    if not settings.MONDAY_DEALS_BOARD_ID:
        errors.append("MONDAY_DEALS_BOARD_ID is required")
    if not settings.MONDAY_WORK_ORDERS_BOARD_ID:
        errors.append("MONDAY_WORK_ORDERS_BOARD_ID is required")
    if not settings.GROQ_API_KEY:
        errors.append("GROQ_API_KEY is required")
    return errors
