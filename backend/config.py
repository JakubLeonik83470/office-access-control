"""Backend configuration and integration paths."""

from __future__ import annotations

import os
import sys
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
PROJECT_DIR = BASE_DIR.parent
DB_PATH = Path(os.environ.get("DB_PATH", BASE_DIR / "data" / "employees.sqlite3"))
API_KEY = os.environ.get("API_KEY", "dev-only-change-me")
DEFAULT_ADMIN_USERNAME = os.environ.get("DEFAULT_ADMIN_USERNAME", "admin")
DEFAULT_ADMIN_PASSWORD = os.environ.get("DEFAULT_ADMIN_PASSWORD", "admin")
HOST = os.environ.get("HOST", "127.0.0.1")
PORT = int(os.environ.get("PORT", "9000"))
DEPLOYMENT_MODE = os.environ.get("DEPLOYMENT_MODE", "development").lower()
REDIS_URL = os.environ.get("REDIS_URL", "redis://127.0.0.1:6379/0")


def validate_production_secrets() -> None:
    if DEPLOYMENT_MODE != "production":
        return

    insecure_api_keys = {"", "dev-only-change-me"}
    insecure_admin_passwords = {"", "admin"}
    if API_KEY in insecure_api_keys or len(API_KEY) < 32:
        raise RuntimeError(
            "API_KEY musi mieć co najmniej 32 znaki i nie może być wartością domyślną."
        )
    if (
        DEFAULT_ADMIN_PASSWORD in insecure_admin_passwords
        or len(DEFAULT_ADMIN_PASSWORD) < 12
    ):
        raise RuntimeError(
            "DEFAULT_ADMIN_PASSWORD musi mieć co najmniej 12 znaków i nie może być wartością domyślną."
        )


def camera_python() -> str:
    return os.environ.get("CAMERA_PYTHON", sys.executable)


def ai_python() -> str:
    configured_python = os.environ.get("AI_PYTHON")
    if not configured_python:
        raise RuntimeError("AI_PYTHON musi wskazywać interpreter workera AI.")
    interpreter = Path(configured_python)
    if not interpreter.is_file():
        raise FileNotFoundError(
            f"Interpreter wskazany przez AI_PYTHON nie istnieje: {interpreter}"
        )
    return str(interpreter)
