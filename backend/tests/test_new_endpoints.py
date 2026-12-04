"""Integration tests for newly added backend endpoints:
auth, dashboard, history, PDF reports, settings, single assignment deletion,
and enriched comparison results.
"""

from __future__ import annotations

import io
from pathlib import Path

import pymupdf
import pytest

from app import create_app
from config import TestingConfig


@pytest.fixture()
def test_app(tmp_path: Path):
    db_path = tmp_path / "test_new_endpoints.db"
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


def _seed_sample_analysis(client):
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
        "Photosynthesis converts sunlight into chemical energy inside plant chloroplasts. "
        "Carbon dioxide and water react to form glucose and oxygen molecules."
    )

    upload_resp = client.post(
        "/api/upload",
        data={
            "files": [
                (io.BytesIO(text_a.encode("utf-8")), "alice_stack.txt"),
                (io.BytesIO(text_b.encode("utf-8")), "bob_stack.txt"),
                (io.BytesIO(text_c.encode("utf-8")), "charlie_bio.txt"),
            ]
        },
        content_type="multipart/form-data",
    )
    assert upload_resp.status_code == 201
    assignments = upload_resp.get_json()["assignments"]

    analyze_resp = client.post("/api/analyze", json={"passage_threshold": 0.55})
    assert analyze_resp.status_code == 200
    results = analyze_resp.get_json()["results"]
    return assignments, results


def test_auth_register_login_me_profile_and_logout(client):
    # Initially unauthenticated
    me_unauth = client.get("/api/auth/me")
    assert me_unauth.status_code == 401
    assert me_unauth.get_json()["authenticated"] is False

    # Register teacher
    reg_resp = client.post(
        "/api/auth/register",
        json={
            "name": "Dr. Meera Patel",
            "email": "meera@university.edu",
            "password": "StrongPassword123!",
        },
    )
    assert reg_resp.status_code == 201
    reg_data = reg_resp.get_json()
    assert reg_data["user"]["role"] == "teacher"
    assert reg_data["user"]["email"] == "meera@university.edu"

    # Duplicate registration rejected
    dup = client.post(
        "/api/auth/register",
        json={
            "name": "Duplicate",
            "email": "meera@university.edu",
            "password": "AnotherPassword1!",
        },
    )
    assert dup.status_code == 409

    # Session active via /api/auth/me
    me_resp = client.get("/api/auth/me")
    assert me_resp.status_code == 200
    assert me_resp.get_json()["authenticated"] is True
    assert me_resp.get_json()["user"]["name"] == "Dr. Meera Patel"

    # Update profile name & password
    upd = client.put(
        "/api/auth/profile",
        json={
            "name": "Prof. Meera Patel",
            "current_password": "StrongPassword123!",
            "new_password": "UpdatedPassword456!",
        },
    )
    assert upd.status_code == 200
    assert upd.get_json()["user"]["name"] == "Prof. Meera Patel"

    # Logout clears session
    assert client.post("/api/auth/logout").status_code == 200
    assert client.get("/api/auth/me").status_code == 401

    # Old password fails, new password succeeds
    bad_login = client.post(
        "/api/auth/login",
        json={"email": "meera@university.edu", "password": "StrongPassword123!"},
    )
    assert bad_login.status_code == 401

    good_login = client.post(
        "/api/auth/login",
        json={"email": "meera@university.edu", "password": "UpdatedPassword456!"},
    )
    assert good_login.status_code == 200
    assert good_login.get_json()["user"]["name"] == "Prof. Meera Patel"


def test_dashboard_and_history_endpoints_return_real_data(client):
    _seed_sample_analysis(client)

    dash_resp = client.get("/api/dashboard")
    assert dash_resp.status_code == 200
    dash = dash_resp.get_json()
    assert dash["success"] is True
    assert dash["stats"]["total_assignments"] == 3
    assert dash["stats"]["total_analyses"] == 3
    assert dash["stats"]["average_similarity"] >= 0.0
    assert len(dash["distribution"]["chart_data"]) == 3
    assert len(dash["recent_analyses"]) == 3
    assert len(dash["top_matches"]) == 3
    assert len(dash["recent_activity"]) >= 6

    # History search & sorting
    hist_search = client.get("/api/history?search=charlie&sort_by=similarity&order=desc")
    assert hist_search.status_code == 200
    hist_data = hist_search.get_json()
    assert hist_data["total"] == 2
    assert all(
        "charlie" in r["assignment_a"].lower() or "charlie" in r["assignment_b"].lower()
        for r in hist_data["results"]
    )

    hist_low = client.get("/api/history?category=Low")
    assert hist_low.status_code == 200
    assert all(r["similarity_category"] == "Low" for r in hist_low.get_json()["results"])


def test_enriched_single_result_and_pdf_report_downloads(client):
    _, results = _seed_sample_analysis(client)
    top_id = results[0]["id"]

    # Enriched GET /api/results/<id> now includes full texts and highlight spans
    single_resp = client.get(f"/api/results/{top_id}")
    assert single_resp.status_code == 200
    result_obj = single_resp.get_json()["result"]
    assert result_obj["assignment_a_text"]
    assert result_obj["assignment_b_text"]
    assert "highlights" in result_obj
    assert "assignment_a_highlights" in result_obj["highlights"]

    # Reports summary JSON
    summary_resp = client.get("/api/reports/summary")
    assert summary_resp.status_code == 200
    summary_json = summary_resp.get_json()
    assert summary_json["stats"]["total_analyses"] == 3
    assert len(summary_json["comparisons"]) == 3

    # Download single comparison PDF and verify it parses with PyMuPDF
    pdf_resp = client.get(f"/api/report/{top_id}/pdf")
    assert pdf_resp.status_code == 200
    assert pdf_resp.mimetype == "application/pdf"
    doc = pymupdf.open(stream=pdf_resp.data, filetype="pdf")
    full_text = "".join(page.get_text() for page in doc)
    doc.close()
    assert "Assignment Similarity Comparison Report" in full_text
    assert results[0]["assignment_a"] in full_text

    # Download overall summary PDF
    sum_pdf_resp = client.get("/api/reports/summary/pdf")
    assert sum_pdf_resp.status_code == 200
    assert sum_pdf_resp.mimetype == "application/pdf"
    sum_doc = pymupdf.open(stream=sum_pdf_resp.data, filetype="pdf")
    sum_text = "".join(page.get_text() for page in sum_doc)
    sum_doc.close()
    assert "Assignment Similarity Summary Report" in sum_text

    # 404 on non-existent PDF report
    assert client.get("/api/report/999999/pdf").status_code == 404


def test_settings_persistence_and_single_assignment_delete(client):
    # Read default settings
    get_resp = client.get("/api/settings")
    assert get_resp.status_code == 200
    initial = get_resp.get_json()["settings"]
    assert initial["high_threshold"] == 75.0
    assert initial["medium_threshold"] == 40.0

    # Invalid threshold rejected (medium >= high)
    bad_resp = client.put(
        "/api/settings",
        json={"high_threshold": 50.0, "medium_threshold": 60.0},
    )
    assert bad_resp.status_code == 400

    # Valid update persists
    upd_resp = client.put(
        "/api/settings",
        json={
            "settings": {
                "high_threshold": 80.0,
                "medium_threshold": 45.0,
                "passage_threshold": 0.65,
                "max_file_size_mb": 10.0,
                "allowed_extensions": ["pdf", "txt"],
                "institution_name": "National Tech University",
            },
            "profile": {"name": "Dr. Amitoj"},
        },
    )
    assert upd_resp.status_code == 200
    saved = upd_resp.get_json()
    assert saved["settings"]["high_threshold"] == 80.0
    assert saved["settings"]["allowed_extensions"] == ["pdf", "txt"]
    assert saved["profile"]["name"] == "Dr. Amitoj"

    # Single assignment delete
    assignments, _ = _seed_sample_analysis(client)
    del_id = assignments[0]["id"]
    del_resp = client.delete(f"/api/assignments/{del_id}")
    assert del_resp.status_code == 200
    assert del_resp.get_json()["deleted_id"] == del_id
    assert client.delete(f"/api/assignments/{del_id}").status_code == 404


def test_persisted_settings_hydrate_on_app_restart(tmp_path: Path):
    db_path = tmp_path / "restart_settings.db"
    upload_dir = tmp_path / "uploads"

    app1 = create_app(
        config_class=TestingConfig,
        config_overrides={"DATABASE_PATH": str(db_path), "UPLOAD_FOLDER": str(upload_dir)},
    )
    resp = app1.test_client().put(
        "/api/settings",
        json={"high_threshold": 82.0, "medium_threshold": 48.0, "passage_threshold": 0.7},
    )
    assert resp.status_code == 200

    # Simulate fresh process startup reading the same SQLite database
    app2 = create_app(
        config_class=TestingConfig,
        config_overrides={"DATABASE_PATH": str(db_path), "UPLOAD_FOLDER": str(upload_dir)},
    )
    assert app2.config["SIMILARITY_HIGH_THRESHOLD"] == 82.0
    assert app2.config["SIMILARITY_MEDIUM_THRESHOLD"] == 48.0
    assert app2.config["PASSAGE_SIMILARITY_THRESHOLD"] == 0.7


def test_malformed_payloads_thresholds_dates_and_unicode_highlights(client):
    # Non-dict JSON payloads must return 400 (never 500 AttributeError)
    for endpoint in ("/api/upload", "/api/analyze", "/api/auth/login", "/api/auth/register"):
        resp = client.post(endpoint, json=["not", "an", "object"])
        assert resp.status_code == 400
        assert resp.get_json()["success"] is False

    # Upload via alternative multipart field name `files[]`
    up = client.post(
        "/api/upload",
        data={
            "files[]": [
                (io.BytesIO(b"A stack is a linear data structure using last in first out order."), "u1.txt"),
                (io.BytesIO(b"A stack is a linear data structure using last in first out order."), "u2.txt"),
            ]
        },
        content_type="multipart/form-data",
    )
    assert up.status_code == 201

    # Explicit null optional params fall back cleanly to defaults
    ok_nulls = client.post(
        "/api/analyze",
        json={"min_words": None, "passage_threshold": None, "high_threshold": None, "medium_threshold": None},
    )
    assert ok_nulls.status_code == 200
    result_id = ok_nulls.get_json()["results"][0]["id"]

    # Boolean IDs and out-of-range thresholds rejected with 400
    assert client.post("/api/analyze", json={"assignment_ids": [True, False]}).status_code == 400
    assert client.post("/api/analyze", json={"passage_threshold": 1.5}).status_code == 400
    assert client.post("/api/analyze", json={"high_threshold": 30, "medium_threshold": 50}).status_code == 400

    # History date validation
    assert client.get("/api/history?date_from=not-a-date").status_code == 400
    assert client.get("/api/history?date_from=2026-12-10&date_to=2026-12-01").status_code == 400

    # Report PDF via ?format=pdf query param
    pdf_resp = client.get(f"/api/report/{result_id}?format=pdf")
    assert pdf_resp.status_code == 200
    assert pdf_resp.mimetype == "application/pdf"

    # Unicode case-expansion safety and repeated passage highlighting
    from services.passage_matcher import compute_matching_segments, find_document_highlight_spans

    unicode_text = "İstanbul algorithms are widely studied in computer science."
    seg = compute_matching_segments(unicode_text, unicode_text)
    for span in seg["passage_a_highlights"]:
        assert 0 <= span["start"] < span["end"] <= len(unicode_text)

    repeated_a = "Stacks follow LIFO ordering. Completely unique alpha section here. Stacks follow LIFO ordering."
    repeated_b = "Stacks follow LIFO ordering. Totally different beta paragraph now. Stacks follow LIFO ordering."
    spans = find_document_highlight_spans(
        repeated_a,
        repeated_b,
        matched_passages=[{"passage_a": "Stacks follow LIFO ordering.", "passage_b": "Stacks follow LIFO ordering."}],
    )
    assert len(spans["assignment_a_highlights"]) == 2
    assert len(spans["assignment_b_highlights"]) == 2


def test_relogin_after_logout_and_serverless_sqlite_reset(client, test_app):
    from database.db import get_connection

    reg = client.post(
        "/api/auth/register",
        json={
            "name": "Amitoj Teacher",
            "email": "amitoj002@gmail.com",
            "password": "MySecretPassword123!",
        },
    )
    assert reg.status_code == 201

    # Logout clears active session
    assert client.post("/api/auth/logout").status_code == 200
    assert client.get("/api/auth/me").status_code == 401

    # Simulate Vercel serverless cold-start wiping /tmp SQLite users table
    with get_connection(test_app.config["DATABASE_PATH"]) as conn:
        conn.execute("DELETE FROM users WHERE email = ?", ("amitoj002@gmail.com",))
        conn.commit()

    # Wrong password must STILL be rejected with 401
    bad_login = client.post(
        "/api/auth/login",
        json={"email": "amitoj002@gmail.com", "password": "WrongPassword999!"},
    )
    assert bad_login.status_code == 401

    # Correct password succeeds and restores the account cleanly
    good_login = client.post(
        "/api/auth/login",
        json={"email": "amitoj002@gmail.com", "password": "MySecretPassword123!"},
    )
    assert good_login.status_code == 200
    assert good_login.get_json()["user"]["email"] == "amitoj002@gmail.com"
    assert client.get("/api/auth/me").status_code == 200


