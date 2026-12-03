"""Flask routes for summary analytics reports and downloadable PDF exports."""

from __future__ import annotations

import io

from flask import Blueprint, current_app, jsonify, send_file

from database.db import (
    get_analysis_result_by_id,
    get_matched_passages_for_result,
    list_analysis_results,
)
from routes.dashboard_routes import _build_dashboard_payload
from services.pdf_report import (
    build_comparison_report_pdf,
    build_summary_report_pdf,
)
from services.ranking import REVIEW_DISCLAIMER, classify_similarity, score_to_percentage

report_bp = Blueprint("report_bp", __name__)


def _build_report_summary_payload() -> dict:
    db_path = current_app.config["DATABASE_PATH"]
    high_threshold = current_app.config["SIMILARITY_HIGH_THRESHOLD"]
    medium_threshold = current_app.config["SIMILARITY_MEDIUM_THRESHOLD"]

    overview = _build_dashboard_payload(
        db_path=db_path,
        high_threshold=high_threshold,
        medium_threshold=medium_threshold,
    )

    all_rows = list_analysis_results(db_path=db_path)
    comparisons = []
    for row in all_rows:
        sim_score = float(row.get("similarity_score") or 0.0)
        pct = score_to_percentage(sim_score)
        category = row.get("similarity_category") or classify_similarity(
            pct,
            high_threshold=high_threshold,
            medium_threshold=medium_threshold,
        )
        comparisons.append(
            {
                "id": row["id"],
                "assignment_a_id": row["assignment_a_id"],
                "assignment_b_id": row["assignment_b_id"],
                "assignment_a": row["assignment_a"],
                "assignment_b": row["assignment_b"],
                "similarity_score": round(sim_score, 4),
                "similarity_percentage": pct,
                "tfidf_percentage": score_to_percentage(float(row.get("tfidf_score") or 0.0)),
                "ngram_percentage": score_to_percentage(float(row.get("ngram_score") or 0.0)),
                "similarity_category": category,
                "matched_passage_count": int(row.get("matched_passage_count") or 0),
                "created_at": row["created_at"],
            }
        )

    return {
        "stats": overview["stats"],
        "distribution": overview["distribution"],
        "top_matches": overview["top_matches"],
        "comparisons": comparisons,
        "disclaimer": REVIEW_DISCLAIMER,
    }


@report_bp.route("/api/reports/summary", methods=["GET"])
def get_reports_summary():
    """Return structured JSON data for the Reports page from actual SQLite records."""
    payload = _build_report_summary_payload()
    return jsonify({"success": True, **payload}), 200


@report_bp.route("/api/reports/summary/pdf", methods=["GET"])
def download_summary_report_pdf():
    """Generate and download an overall PDF summary report of all analyses."""
    payload = _build_report_summary_payload()
    pdf_bytes = build_summary_report_pdf(payload)
    return send_file(
        io.BytesIO(pdf_bytes),
        mimetype="application/pdf",
        as_attachment=True,
        download_name="assignment_similarity_summary_report.pdf",
    )


@report_bp.route("/api/report/<int:result_id>/pdf", methods=["GET"])
def download_comparison_report_pdf(result_id: int):
    """Generate and download a detailed PDF comparison report for a single result ID."""
    db_path = current_app.config["DATABASE_PATH"]
    row = get_analysis_result_by_id(result_id, db_path=db_path)
    if row is None:
        return (
            jsonify({"success": False, "error": f"Comparison report {result_id} not found."}),
            404,
        )

    passages = get_matched_passages_for_result(result_id, db_path=db_path)
    formatted_passages = [
        {
            "id": p["id"],
            "passage_a": p["passage_a"],
            "passage_b": p["passage_b"],
            "similarity_score": round(float(p["similarity_score"]), 4),
            "similarity_percentage": score_to_percentage(p["similarity_score"]),
        }
        for p in passages
    ]

    sim_score = float(row.get("similarity_score") or 0.0)
    percentage = score_to_percentage(sim_score)
    category = row.get("similarity_category") or classify_similarity(
        percentage,
        high_threshold=current_app.config["SIMILARITY_HIGH_THRESHOLD"],
        medium_threshold=current_app.config["SIMILARITY_MEDIUM_THRESHOLD"],
    )

    report_data = {
        "id": row["id"],
        "assignment_a": row["assignment_a"],
        "assignment_b": row["assignment_b"],
        "similarity_percentage": percentage,
        "tfidf_percentage": score_to_percentage(float(row.get("tfidf_score") or 0.0)),
        "ngram_percentage": score_to_percentage(float(row.get("ngram_score") or 0.0)),
        "similarity_category": category,
        "matched_passages": formatted_passages,
        "created_at": row["created_at"],
        "disclaimer": REVIEW_DISCLAIMER,
    }

    pdf_bytes = build_comparison_report_pdf(report_data)
    return send_file(
        io.BytesIO(pdf_bytes),
        mimetype="application/pdf",
        as_attachment=True,
        download_name=f"similarity_report_{result_id}.pdf",
    )
