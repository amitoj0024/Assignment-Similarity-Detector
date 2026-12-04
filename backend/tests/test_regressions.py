"""Regression tests for backend defects found during code audit."""

from __future__ import annotations

import io
import os
import subprocess
import sys
from pathlib import Path

import pytest

from app import create_app
from config import TestingConfig

_BACKEND_DIR = Path(__file__).resolve().parents[1]


def _secret_key_from_fresh_process(extra_env: dict[str, str] | None = None) -> str:
    """Import config in a brand-new interpreter, as a gunicorn worker would."""
    env = os.environ.copy()
    env.pop("SECRET_KEY", None)
    if extra_env:
        env.update(extra_env)
    completed = subprocess.run(
        [sys.executable, "-c", "from config import Config; print(Config.SECRET_KEY)"],
        cwd=str(_BACKEND_DIR),
        env=env,
        capture_output=True,
        text=True,
        check=True,
    )
    return completed.stdout.strip()


def test_session_secret_is_stable_across_processes():
    """Workers must sign session cookies with the same key or logins break at random."""
    first = _secret_key_from_fresh_process()
    second = _secret_key_from_fresh_process()
    assert len(first) >= 32
    assert first == second


def test_explicit_secret_key_env_wins():
    assert (
        _secret_key_from_fresh_process({"SECRET_KEY": "explicit-test-secret"})
        == "explicit-test-secret"
    )


@pytest.fixture()
def client(tmp_path: Path):
    app = create_app(
        config_class=TestingConfig,
        config_overrides={
            "DATABASE_PATH": str(tmp_path / "regressions.db"),
            "UPLOAD_FOLDER": str(tmp_path / "uploads"),
            "CORS_ALLOWED_ORIGINS": ["http://localhost:5173"],
        },
    )
    return app.test_client()


def test_multipart_fallback_when_placeholder_field_is_empty(client):
    """An empty 'files' input must not hide real files sent under 'file'."""
    resp = client.post(
        "/api/upload",
        data={
            "files": (io.BytesIO(b""), ""),
            "file": (
                io.BytesIO(b"A stack follows the last in first out ordering principle."),
                "student.txt",
            ),
        },
        content_type="multipart/form-data",
    )
    assert resp.status_code == 201
    payload = resp.get_json()
    assert payload["success"] is True
    assert [item["filename"] for item in payload["assignments"]] == ["student.txt"]


def test_corrupt_docx_still_reports_extraction_error(client, tmp_path: Path):
    """The broadened DOCX exception handling must still raise a clean API error."""
    resp = client.post(
        "/api/upload",
        data={
            "files": (io.BytesIO(b"not-a-real-zip-docx"), "broken.docx"),
        },
        content_type="multipart/form-data",
    )
    assert resp.status_code == 400
    assert resp.get_json()["success"] is False
