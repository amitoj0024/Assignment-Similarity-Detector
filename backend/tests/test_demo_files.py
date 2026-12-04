"""End-to-end check that the bundled TXT/PDF/DOCX demo files exercise the similarity engine."""

from __future__ import annotations

from pathlib import Path

import pytest

from app import create_app
from config import TestingConfig

DEMO_DIR = Path(__file__).resolve().parents[2] / "demo"
DEMO_FILES = ("student_1.txt", "student_2.pdf", "student_3.docx")


@pytest.fixture()
def client(tmp_path: Path):
    app = create_app(
        config_class=TestingConfig,
        config_overrides={
            "DATABASE_PATH": str(tmp_path / "demo.db"),
            "UPLOAD_FOLDER": str(tmp_path / "uploads"),
            "CORS_ALLOWED_ORIGINS": ["http://localhost:5173"],
        },
    )
    return app.test_client()


def test_demo_files_upload_extract_and_analyze(client):
    for name in DEMO_FILES:
        assert (DEMO_DIR / name).is_file(), f"Missing demo file: {name}"

    handles = [(DEMO_DIR / name).open("rb") for name in DEMO_FILES]
    try:
        upload = client.post(
            "/api/upload",
            data={"files": list(zip(handles, DEMO_FILES))},
            content_type="multipart/form-data",
        )
    finally:
        for handle in handles:
            handle.close()

    assert upload.status_code == 201
    payload = upload.get_json()
    assert payload["success"] is True
    assert payload["errors"] == []
    assert [item["filename"] for item in payload["assignments"]] == list(DEMO_FILES)
    assert all(item["word_count"] > 50 for item in payload["assignments"])

    analysis = client.post("/api/analyze", json={"passage_threshold": 0.55})
    assert analysis.status_code == 200
    data = analysis.get_json()
    assert data["success"] is True
    assert data["pair_count"] == 3  # 3 files -> 3 unique pairs

    for result in data["results"]:
        assert result["similarity_percentage"] >= 60.0
        assert result["matched_passages"]
        assert any(
            "stack" in mp["passage_a"].lower() for mp in result["matched_passages"]
        )
    assert any(r["similarity_category"] == "High" for r in data["results"])

    # The demo result must also produce a valid downloadable PDF report.
    pdf = client.get(f"/api/report/{data['results'][0]['id']}/pdf")
    assert pdf.status_code == 200
    assert pdf.mimetype == "application/pdf"
    assert pdf.data.startswith(b"%PDF")
