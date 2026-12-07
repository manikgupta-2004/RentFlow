"""Application configuration loaded from environment variables."""

from datetime import timedelta
import os
from pathlib import Path
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env")


class Config:
    """Base configuration for the RentFlow Flask API."""

    SECRET_KEY = os.getenv("JWT_SECRET_KEY", "dev-only-change-before-deploy")
    JWT_SECRET_KEY = os.getenv("JWT_SECRET_KEY", "dev-only-change-before-deploy")
    JWT_ACCESS_TOKEN_EXPIRES = timedelta(
        hours=int(os.getenv("JWT_ACCESS_TOKEN_EXPIRES_HOURS", "12"))
    )

    DB_HOST = os.getenv("DB_HOST", "127.0.0.1")
    DB_PORT = int(os.getenv("DB_PORT", "3306"))
    DB_USER = os.getenv("DB_USER", "root")
    DB_PASSWORD = os.getenv("DB_PASSWORD", "")
    DB_NAME = os.getenv("DB_NAME", "rentflow")
    DB_SSL_CA = os.getenv("DB_SSL_CA", "").strip()
    DB_SSL_CA_PEM = os.getenv("DB_SSL_CA_PEM", "").strip()
    DB_SSL_DISABLED = os.getenv("DB_SSL_DISABLED", "").strip().lower() in ("1", "true", "yes")

    CORS_ORIGINS = [
        origin.strip()
        for origin in os.getenv("CORS_ORIGINS", "*").split(",")
        if origin.strip()
    ]

    RENT_GRACE_PERIOD_DAYS = int(os.getenv("RENT_GRACE_PERIOD_DAYS", "5"))
