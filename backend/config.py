"""Centralized configuration for the Assignment Similarity Detector backend.

Reads sensitive and environment-specific settings from environment variables
(and an optional .env file during local development) so secrets are never
hardcoded in source control.
"""

import hashlib
import os
import secrets
from pathlib import Path
from dotenv import load_dotenv

# Resolve backend/ directory regardless of where the app is launched from.
BASE_DIR = Path(__file__).resolve().parent

# Load variables from backend/.env if the file exists.
load_dotenv(BASE_DIR / ".env")

# Storage paths (use writable /tmp on serverless platforms like Vercel)
_IS_SERVERLESS: bool = bool(os.environ.get("VERCEL"))
_RUNTIME_BASE: Path = Path("/tmp/similix") if _IS_SERVERLESS else BASE_DIR


def _resolve_secret_key() -> str:
    """Return a session-signing key that is stable across app workers/processes.

    Gunicorn forks separate workers that each import this module, and serverless
    platforms may import it in several invocations. A per-process random key
    makes session cookies signed by one worker invalid in another, so users get
    logged out at random. An explicit SECRET_KEY always wins; otherwise a
    generated key is persisted once in the runtime directory and reused.
    """
    configured = os.environ.get("SECRET_KEY")
    if configured:
        return configured

    if _IS_SERVERLESS:
        # Derive a consistent signing key across Vercel serverless instances when
        # SECRET_KEY is not explicitly set in Vercel Environment Variables.
        seed = "|".join(
            [
                os.environ.get("VERCEL_PROJECT_ID", ""),
                os.environ.get("VERCEL_ORG_ID", ""),
                os.environ.get("VERCEL_GIT_REPO_ID", ""),
                os.environ.get("VERCEL_GIT_REPO_SLUG", "similix"),
            ]
        )
        return hashlib.sha256(f"similix-vercel-key:{seed}".encode("utf-8")).hexdigest()

    key_file = _RUNTIME_BASE / ".secret_key"
    try:
        key_file.parent.mkdir(parents=True, exist_ok=True)
        if key_file.is_file():
            existing = key_file.read_text(encoding="utf-8").strip()
            if existing:
                return existing
        generated = secrets.token_hex(32)
        key_file.write_text(generated, encoding="utf-8")
        return generated
    except OSError:
        # Read-only runtime: fall back to a per-process key rather than failing startup.
        return secrets.token_hex(32)


def _parse_csv_env(var_name: str, default: str) -> list[str]:
    """Split a comma-separated environment variable into clean non-empty items."""
    raw = os.environ.get(var_name, default)
    return [item.strip() for item in raw.split(",") if item.strip()]


class Config:
    """Base application configuration."""

    # Secret key used by Flask for session/token signing. Stable across workers.
    SECRET_KEY: str = _resolve_secret_key()
    DEBUG: bool = os.environ.get("FLASK_DEBUG", "false").lower() == "true"
    SESSION_COOKIE_HTTPONLY: bool = True
    SESSION_COOKIE_SAMESITE: str = "None" if _IS_SERVERLESS else "Lax"
    SESSION_COOKIE_SECURE: bool = _IS_SERVERLESS

    UPLOAD_FOLDER: str = str(
        Path(os.environ.get("UPLOAD_FOLDER", _RUNTIME_BASE / "uploads")).resolve()
    )
    DATABASE_PATH: str = str(
        Path(
            os.environ.get(
                "DATABASE_PATH", _RUNTIME_BASE / "database" / "assignments.db"
            )
        ).resolve()
    )
    NLTK_DATA_DIR: str = str(
        Path(os.environ.get("NLTK_DATA_DIR", _RUNTIME_BASE / "nltk_data")).resolve()
    )

    # File upload restrictions
    ALLOWED_EXTENSIONS: frozenset[str] = frozenset({"pdf", "docx", "txt"})
    MAX_FILE_SIZE_BYTES: int = int(
        os.environ.get("MAX_FILE_SIZE_BYTES", 5 * 1024 * 1024)  # 5 MB per file
    )
    MAX_CONTENT_LENGTH: int = int(
        os.environ.get("MAX_CONTENT_LENGTH", 25 * 1024 * 1024)  # 25 MB total request
    )

    # CORS settings for React + Vite frontend, Vercel frontend, and GitHub Pages
    CORS_ALLOWED_ORIGINS: list[str] = _parse_csv_env(
        "CORS_ALLOWED_ORIGINS",
        "http://localhost:5173,http://127.0.0.1:5173,https://amitoj0024.github.io,https://assignment-similarity-detector-p1p7.vercel.app",
    )

    # Configurable similarity classification thresholds (percentages 0-100).
    # Note: These categories are review indicators for teachers, not proof of plagiarism.
    SIMILARITY_HIGH_THRESHOLD: float = float(
        os.environ.get("SIMILARITY_HIGH_THRESHOLD", 75.0)
    )
    SIMILARITY_MEDIUM_THRESHOLD: float = float(
        os.environ.get("SIMILARITY_MEDIUM_THRESHOLD", 40.0)
    )

    # Minimum passage-level similarity ratio (0.0 - 1.0) to report a match.
    PASSAGE_SIMILARITY_THRESHOLD: float = float(
        os.environ.get("PASSAGE_SIMILARITY_THRESHOLD", 0.60)
    )


class TestingConfig(Config):
    """Configuration overrides used during automated Pytest runs."""

    TESTING: bool = True
    DEBUG: bool = False
