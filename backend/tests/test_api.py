"""Integration tests for SQLite database operations and Flask REST APIs."""

from __future__ import annotations

import io
from pathlib import Path

import docx
import pymupdf
import pytest

from app import create_app
from config import TestingConfig
from database.db import (
    create_user,
    get_connection,
    list_assignments,
    verify_user_credentials,
)


@pytest.fixture()
def test_app(tmp_path: Path):
    """Create an isolated Flask app backed by a temporary SQLite database and uploads dir."""
    db_path = tmp_path / "test_assignments.db"
    upload_dir = tmp_path / "uploads"

    app = create_app(
        config_class=TestingConfig,
        config_overrides={
            "DATABASE_PATH": str(db_path),
            "UPLOAD_FOLDER": str(upload_dir),
            "CORS_ALLOWED_ORIGINS": ["http://localhost:5173"],
        },
    )
    yield app


@pytest.fixture()
def client(test_app):
    return test_app.test_client()


def _pdf_bytes(text: str) -> bytes:
    doc = pymupdf.open()
    page = doc.new_page()
    page.insert_text((72, 72), text)
    raw = doc.tobytes()
    doc.close()
    return raw


def _docx_bytes(text: str) -> bytes:
    document = docx.Document()
    document.add_paragraph(text)
    buf = io.BytesIO()
    document.save(buf)
    return buf.getvalue()


# ---------------------------------------------------------------------------
# Database & Security Tests
# ---------------------------------------------------------------------------


def test_user_password_is_hashed_never_plaintext(test_app):
    db_path = test_app.config["DATABASE_PATH"]
    created = create_user(
        name="Prof. Sharma",
        email="sharma@college.edu",
        password="SuperSecretPassword123!",
        role="teacher",
        db_path=db_path,
    )
    assert created["email"] == "sharma@college.edu"

    # Confirm plaintext password is NOT stored in SQLite
    with get_connection(db_path) as conn:
        row = conn.execute(
            "SELECT password_hash FROM users WHERE id = ?",
            (created["id"],),
        ).fetchone()
    assert row["password_hash"] != "SuperSecretPassword123!"
    assert "SuperSecretPassword123!" not in row["password_hash"]

    assert verify_user_credentials("sharma@college.edu", "SuperSecretPassword123!", db_path=db_path)
    assert verify_user_credentials("sharma@college.edu", "WrongPassword", db_path=db_path) is None


# ---------------------------------------------------------------------------
# Health & CORS Tests
# ---------------------------------------------------------------------------


def test_health_endpoint_and_cors_header(client):
    resp = client.get("/api/health", headers={"Origin": "http://localhost:5173"})
    assert resp.status_code == 200
    data = resp.get_json()
    assert data["success"] is True
    assert data["status"] == "ok"
    assert resp.headers.get("Access-Control-Allow-Origin") == "http://localhost:5173"
    assert resp.headers.get("X-Content-Type-Options") == "nosniff"


# ---------------------------------------------------------------------------
# Full Upload -> Analyze -> Results -> Report Workflow Tests
# ---------------------------------------------------------------------------


def test_upload_multiple_formats_and_run_full_analysis_pipeline(client, test_app):
    text_a = (
        "A stack is a linear data structure that follows the last in first out principle. "
        "Elements are added and removed only from the top. "
        "Stacks are used in function calls and undo features."
    )
    text_b = (
        "A stack is a linear data structure that follows the last in first out principle. "
        "Elements are added and removed only from the top in memory. "
        "Function calls rely on call stacks."
    )
    text_c = (
        "A queue serves requests in arrival order. The first element inserted is the "
        "first one removed, which suits printer jobs and task scheduling in operating systems."
    )

    upload_resp = client.post(
        "/api/upload",
        data={
            "files": [
                (io.BytesIO(text_a.encode("utf-8")), "asha.txt"),
                (io.BytesIO(_pdf_bytes(text_b)), "ravi.pdf"),
                (io.BytesIO(_docx_bytes(text_c)), "john.docx"),
            ]
        },
        content_type="multipart/form-data",
    )
    assert upload_resp.status_code == 201
    upload_data = upload_resp.get_json()
    assert upload_data["success"] is True
    assert len(upload_data["assignments"]) == 3

    # Verify assignments persisted in SQLite
    stored = list_assignments(db_path=test_app.config["DATABASE_PATH"])
    assert len(stored) == 3

    # Run similarity analysis
    analyze_resp = client.post("/api/analyze", json={"passage_threshold": 0.55})
    assert analyze_resp.status_code == 200
    analyze_data = analyze_resp.get_json()
    assert analyze_data["success"] is True
    assert analyze_data["message"] == "Analysis completed successfully"
    assert len(analyze_data["results"]) == 3  # 3 * 2 / 2 unique pairs

    top_result = analyze_data["results"][0]
    assert {top_result["assignment_a"], top_result["assignment_b"]} == {"asha.txt", "ravi.pdf"}
    assert top_result["similarity_percentage"] > analyze_data["results"][-1]["similarity_percentage"]
    assert len(top_result["matched_passages"]) >= 1

    # Fetch all results via GET /api/results
    results_resp = client.get("/api/results")
    assert results_resp.status_code == 200
    results_data = results_resp.get_json()
    assert results_data["count"] == 3
    assert results_data["results"][0]["id"] == top_result["id"]

    # Fetch single result via GET /api/results/<id>
    single_resp = client.get(f"/api/results/{top_result['id']}")
    assert single_resp.status_code == 200
    single_data = single_resp.get_json()
    assert single_data["result"]["id"] == top_result["id"]
    assert len(single_data["result"]["matched_passages"]) >= 1

    # Fetch detailed report via GET /api/report/<id>
    report_resp = client.get(f"/api/report/{top_result['id']}")
    assert report_resp.status_code == 200
    report_data = report_resp.get_json()["report"]
    assert report_data["assignment_a_text"]
    assert report_data["assignment_b_text"]
    assert len(report_data["highlights"]["assignment_a_highlights"]) >= 1


def test_upload_json_pasted_submissions_and_min_words_filtering(client):
    resp = client.post(
        "/api/upload",
        json={
            "assignments": [
                {
                    "filename": "asha.txt",
                    "text": (
                        "A stack is a linear data structure that follows the last in first out principle. "
                        "Elements are added and removed only from the top."
                    ),
                },
                {
                    "filename": "meena.txt",
                    "text": (
                        "In a stack the newest item leaves first. "
                        "Elements are added and removed only from the top, much like a pile of plates."
                    ),
                },
                {"filename": "sara.txt", "text": "Too short"},
                {"filename": "vikram.txt", "text": ""},
            ]
        },
    )
    assert resp.status_code == 201
    ids = [item["id"] for item in resp.get_json()["assignments"]]

    analyze_resp = client.post(
        "/api/analyze",
        json={"assignment_ids": ids, "min_words": 12},
    )
    assert analyze_resp.status_code == 200
    data = analyze_resp.get_json()
    assert len(data["results"]) == 1
    assert [u["filename"] for u in data["unscored_assignments"]] == ["sara.txt", "vikram.txt"]


def test_invalid_file_upload_and_missing_resources_return_proper_errors(client):
    bad_upload = client.post(
        "/api/upload",
        data={"files": (io.BytesIO(b"executable"), "malware.exe")},
        content_type="multipart/form-data",
    )
    assert bad_upload.status_code == 400
    assert bad_upload.get_json()["success"] is False

    # Analyze with fewer than 2 assignments
    too_few = client.post("/api/analyze", json={})
    assert too_few.status_code == 400

    # Non-existent result and report IDs
    assert client.get("/api/results/99999").status_code == 404
    assert client.get("/api/report/99999").status_code == 404


def test_student_session_cannot_access_teacher_endpoints(client, test_app):
    db_path = test_app.config["DATABASE_PATH"]
    student = create_user(
        name="Student One",
        email="student@college.edu",
        password="StudentPassword1!",
        role="student",
        db_path=db_path,
    )

    with client.session_transaction() as sess:
        sess["user_id"] = student["id"]

    # Even if client tries to spoof a teacher header, backend checks SQLite role
    resp = client.post(
        "/api/analyze",
        json={},
        headers={"X-User-Role": "teacher"},
    )
    assert resp.status_code == 403
    assert resp.get_json()["success"] is False


def test_clear_endpoint_wipes_assignments_results_and_uploaded_files(client, test_app):
    upload_resp = client.post(
        "/api/upload",
        data={
            "files": [
                (
                    io.BytesIO(b"A stack follows the last in first out ordering principle."),
                    "s1.txt",
                ),
                (
                    io.BytesIO(b"A queue follows the first in first out ordering principle."),
                    "s2.txt",
                ),
            ]
        },
        content_type="multipart/form-data",
    )
    assert upload_resp.status_code == 201
    assert client.post("/api/analyze", json={}).status_code == 200

    clear_resp = client.delete("/api/clear")
    assert clear_resp.status_code == 200
    clear_data = clear_resp.get_json()
    assert clear_data["success"] is True
    assert clear_data["deleted"]["assignments_deleted"] == 2
    assert clear_data["deleted"]["results_deleted"] == 1
    assert clear_data["deleted"]["files_removed"] == 2

    assert client.get("/api/assignments").get_json()["count"] == 0
    assert client.get("/api/results").get_json()["count"] == 0
