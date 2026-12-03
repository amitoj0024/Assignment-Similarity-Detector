"""Persistent SQLite-backed application settings store.

Stores teacher-configurable similarity thresholds, upload preferences, and UI/app
preferences in an `app_settings` key-value table so settings survive restarts while
falling back cleanly to Flask config defaults.
"""

from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Any, Mapping

from config import Config
from database.db import get_connection

_CREATE_SETTINGS_TABLE_SQL = """
CREATE TABLE IF NOT EXISTS app_settings (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL
);
"""

SUPPORTED_EXTENSIONS = ("pdf", "docx", "txt")


def ensure_settings_table(db_path: str | Path = Config.DATABASE_PATH) -> None:
    """Create the `app_settings` table if it does not already exist."""
    with get_connection(db_path) as conn:
        conn.execute(_CREATE_SETTINGS_TABLE_SQL)
        conn.commit()


def default_settings(app_config: Mapping[str, Any] | None = None) -> dict[str, Any]:
    """Return baseline settings derived from Flask app config or Config defaults."""
    cfg = app_config or {}
    high = float(cfg.get("SIMILARITY_HIGH_THRESHOLD", Config.SIMILARITY_HIGH_THRESHOLD))
    medium = float(
        cfg.get("SIMILARITY_MEDIUM_THRESHOLD", Config.SIMILARITY_MEDIUM_THRESHOLD)
    )
    passage = float(
        cfg.get("PASSAGE_SIMILARITY_THRESHOLD", Config.PASSAGE_SIMILARITY_THRESHOLD)
    )
    max_bytes = int(cfg.get("MAX_FILE_SIZE_BYTES", Config.MAX_FILE_SIZE_BYTES))
    allowed = sorted(
        list(cfg.get("ALLOWED_EXTENSIONS", Config.ALLOWED_EXTENSIONS))
    )

    return {
        "high_threshold": round(high, 2),
        "medium_threshold": round(medium, 2),
        "passage_threshold": round(passage, 2),
        "min_words": 0,
        "max_file_size_mb": round(max_bytes / (1024 * 1024), 2),
        "allowed_extensions": allowed,
        "email_notifications": True,
        "auto_analyze_on_upload": False,
        "institution_name": "",
        "department": "",
    }


def get_settings(
    db_path: str | Path = Config.DATABASE_PATH,
    app_config: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """Read merged settings (defaults overridden by persisted SQLite values)."""
    ensure_settings_table(db_path)
    merged = default_settings(app_config)

    with get_connection(db_path) as conn:
        rows = conn.execute("SELECT key, value FROM app_settings").fetchall()

    for row in rows:
        key = row["key"]
        if key not in merged:
            continue
        try:
            merged[key] = json.loads(row["value"])
        except (TypeError, json.JSONDecodeError):
            continue

    return merged


def update_settings(
    updates: Mapping[str, Any],
    db_path: str | Path = Config.DATABASE_PATH,
    app_config: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """Validate and persist updated application settings in SQLite."""
    current = get_settings(db_path=db_path, app_config=app_config)
    candidate = dict(current)

    if "high_threshold" in updates:
        raw_val = updates["high_threshold"]
        if isinstance(raw_val, bool):
            raise ValueError("'high_threshold' must be a number between 1 and 100.")
        try:
            val = float(raw_val)
        except (TypeError, ValueError) as exc:
            raise ValueError("'high_threshold' must be a number between 1 and 100.") from exc
        if not math.isfinite(val) or not (1.0 <= val <= 100.0):
            raise ValueError("'high_threshold' must be between 1 and 100.")
        candidate["high_threshold"] = round(val, 2)

    if "medium_threshold" in updates:
        raw_val = updates["medium_threshold"]
        if isinstance(raw_val, bool):
            raise ValueError("'medium_threshold' must be a number between 0 and 99.")
        try:
            val = float(raw_val)
        except (TypeError, ValueError) as exc:
            raise ValueError("'medium_threshold' must be a number between 0 and 99.") from exc
        if not math.isfinite(val) or not (0.0 <= val < 100.0):
            raise ValueError("'medium_threshold' must be between 0 and 99.")
        candidate["medium_threshold"] = round(val, 2)

    if candidate["medium_threshold"] >= candidate["high_threshold"]:
        raise ValueError("'medium_threshold' must be strictly less than 'high_threshold'.")

    if "passage_threshold" in updates:
        raw_val = updates["passage_threshold"]
        if isinstance(raw_val, bool):
            raise ValueError("'passage_threshold' must be a number between 0.1 and 1.0.")
        try:
            val = float(raw_val)
        except (TypeError, ValueError) as exc:
            raise ValueError("'passage_threshold' must be a number between 0.1 and 1.0.") from exc
        if not math.isfinite(val) or not (0.1 <= val <= 1.0):
            raise ValueError("'passage_threshold' must be between 0.1 and 1.0.")
        candidate["passage_threshold"] = round(val, 2)

    if "min_words" in updates:
        raw_val = updates["min_words"]
        if isinstance(raw_val, bool):
            raise ValueError("'min_words' must be a non-negative integer.")
        try:
            val = int(raw_val)
        except (TypeError, ValueError) as exc:
            raise ValueError("'min_words' must be a non-negative integer.") from exc
        if val < 0 or val > 10000:
            raise ValueError("'min_words' must be between 0 and 10000.")
        candidate["min_words"] = val

    if "max_file_size_mb" in updates:
        raw_val = updates["max_file_size_mb"]
        if isinstance(raw_val, bool):
            raise ValueError("'max_file_size_mb' must be a number between 1 and 25.")
        try:
            val = float(raw_val)
        except (TypeError, ValueError) as exc:
            raise ValueError("'max_file_size_mb' must be a number between 1 and 25.") from exc
        if not math.isfinite(val) or not (1.0 <= val <= 25.0):
            raise ValueError("'max_file_size_mb' must be between 1 and 25.")
        candidate["max_file_size_mb"] = round(val, 2)

    if "allowed_extensions" in updates:
        raw_exts = updates["allowed_extensions"]
        if not isinstance(raw_exts, list) or not raw_exts:
            raise ValueError("'allowed_extensions' must be a non-empty list.")
        cleaned = []
        for ext in raw_exts:
            norm = str(ext).strip().lower().lstrip(".")
            if norm not in SUPPORTED_EXTENSIONS:
                raise ValueError(
                    f"Unsupported extension '{ext}'. Allowed values: {', '.join(SUPPORTED_EXTENSIONS)}."
                )
            if norm not in cleaned:
                cleaned.append(norm)
        candidate["allowed_extensions"] = sorted(cleaned)

    for bool_key in ("email_notifications", "auto_analyze_on_upload"):
        if bool_key in updates:
            if not isinstance(updates[bool_key], bool):
                raise ValueError(f"'{bool_key}' must be a boolean.")
            candidate[bool_key] = updates[bool_key]

    for str_key in ("institution_name", "department"):
        if str_key in updates:
            val = updates[str_key]
            if not isinstance(val, str) or len(val.strip()) > 120:
                raise ValueError(f"'{str_key}' must be a string up to 120 characters.")
            candidate[str_key] = val.strip()

    ensure_settings_table(db_path)
    with get_connection(db_path) as conn:
        conn.executemany(
            """
            INSERT INTO app_settings (key, value)
            VALUES (?, ?)
            ON CONFLICT(key) DO UPDATE SET value = excluded.value
            """,
            [(k, json.dumps(v)) for k, v in candidate.items()],
        )
        conn.commit()

    return candidate
