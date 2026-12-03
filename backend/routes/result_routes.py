"""Flask routes for health checks, stored similarity results, and detailed reports."""

from __future__ import annotations

import io

from flask import Blueprint, current_app, jsonify, request, send_file

from database.db import (
    get_analysis_result_by_id,
    get_matched_passages_for_result,
    list_analysis_results,
)
from services.passage_matcher import (
    compute_matching_segments,
    find_document_highlight_spans,
)
from services.pdf_report import build_comparison_report_pdf
from services.ranking import REVIEW_DISCLAIMER, classify_similarity, score_to_percentage

result_bp = Blueprint("result_bp", __name__)


def _format_result_summary(row: dict) -> dict:
    """Convert a database analysis_results row into a consistent API payload."""
    sim_score = float(row.get("similarity_score") or 0.0)
    tfidf_score = float(row.get("tfidf_score") or 0.0)
    ngram_score = float(row.get("ngram_score") or 0.0)
    percentage = score_to_percentage(sim_score)
    category = row.get("similarity_category") or classify_similarity(
        percentage,
        high_threshold=current_app.config["SIMILARITY_HIGH_THRESHOLD"],
        medium_threshold=current_app.config["SIMILARITY_MEDIUM_THRESHOLD"],
    )
    return {
        "id": row["id"],
        "assignment_a_id": row["assignment_a_id"],
        "assignment_b_id": row["assignment_b_id"],
        "assignment_a": row["assignment_a"],
        "assignment_b": row["assignment_b"],
        "similarity_score": round(sim_score, 4),
        "similarity_percentage": percentage,
        "tfidf_percentage": score_to_percentage(tfidf_score),
        "ngram_percentage": score_to_percentage(ngram_score),
        "similarity_category": category,
        "matched_passage_count": int(row.get("matched_passage_count") or 0),
        "created_at": row["created_at"],
        "disclaimer": REVIEW_DISCLAIMER,
    }


@result_bp.route("/api/health", methods=["GET"])
def health_check():
    """Confirm the backend server is up and responsive."""
    return (
        jsonify(
            {
                "success": True,
                "status": "ok",
                "service": "Assignment Similarity Detector API",
            }
        ),
        200,
    )


@result_bp.route("/api/results", methods=["GET"])
def fetch_all_results():
    """Return all stored similarity comparison results ordered highest first."""
    db_path = current_app.config["DATABASE_PATH"]
    rows = list_analysis_results(db_path=db_path)
    formatted = [_format_result_summary(row) for row in rows]

    return (
        jsonify(
            {
                "success": True,
                "count": len(formatted),
                "results": formatted,
                "disclaimer": REVIEW_DISCLAIMER,
            }
        ),
        200,
    )


@result_bp.route("/api/results/<int:result_id>", methods=["GET"])
def fetch_single_result(result_id: int):
    """Fetch a single similarity comparison result and its stored matched passages."""
    db_path = current_app.config["DATABASE_PATH"]
    row = get_analysis_result_by_id(result_id, db_path=db_path)
    if row is None:
        return (
            jsonify({"success": False, "error": f"Analysis result {result_id} not found."}),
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
            "highlights": compute_matching_segments(p["passage_a"], p["passage_b"]),
        }
        for p in passages
    ]

    doc_highlights = find_document_highlight_spans(
        row["assignment_a_text"],
        row["assignment_b_text"],
        matched_passages=formatted_passages,
    )

    summary = _format_result_summary(row)
    summary["assignment_a_text"] = row["assignment_a_text"]
    summary["assignment_b_text"] = row["assignment_b_text"]
    summary["matched_passage_count"] = len(formatted_passages)
    summary["matched_passages"] = formatted_passages
    summary["highlights"] = doc_highlights

    return jsonify({"success": True, "result": summary}), 200


@result_bp.route("/api/report/<int:result_id>", methods=["GET"])
def fetch_detailed_report(result_id: int):
    """Fetch a detailed comparison report with original texts, passages, and highlights."""
    db_path = current_app.config["DATABASE_PATH"]
    row = get_analysis_result_by_id(result_id, db_path=db_path)
    if row is None:
        return (
            jsonify({"success": False, "error": f"Comparison report {result_id} not found."}),
            404,
        )

    passages = get_matched_passages_for_result(result_id, db_path=db_path)
    detailed_passages = []
    for p in passages:
        detailed_passages.append(
            {
                "id": p["id"],
                "passage_a": p["passage_a"],
                "passage_b": p["passage_b"],
                "similarity_score": round(float(p["similarity_score"]), 4),
                "similarity_percentage": score_to_percentage(p["similarity_score"]),
                "highlights": compute_matching_segments(p["passage_a"], p["passage_b"]),
            }
        )

    doc_highlights = find_document_highlight_spans(
        row["assignment_a_text"],
        row["assignment_b_text"],
        matched_passages=detailed_passages,
    )

    sim_score = float(row.get("similarity_score") or 0.0)
    tfidf_score = float(row.get("tfidf_score") or 0.0)
    ngram_score = float(row.get("ngram_score") or 0.0)
    percentage = score_to_percentage(sim_score)
    category = row.get("similarity_category") or classify_similarity(
        percentage,
        high_threshold=current_app.config["SIMILARITY_HIGH_THRESHOLD"],
        medium_threshold=current_app.config["SIMILARITY_MEDIUM_THRESHOLD"],
    )

    report = {
        "id": row["id"],
        "assignment_a_id": row["assignment_a_id"],
        "assignment_b_id": row["assignment_b_id"],
        "assignment_a": row["assignment_a"],
        "assignment_b": row["assignment_b"],
        "assignment_a_text": row["assignment_a_text"],
        "assignment_b_text": row["assignment_b_text"],
        "similarity_score": round(sim_score, 4),
        "similarity_percentage": percentage,
        "tfidf_percentage": score_to_percentage(tfidf_score),
        "ngram_percentage": score_to_percentage(ngram_score),
        "similarity_category": category,
        "matched_passages": detailed_passages,
        "highlights": doc_highlights,
        "created_at": row["created_at"],
        "disclaimer": REVIEW_DISCLAIMER,
    }

    if (request.args.get("format") or "").strip().lower() == "pdf":
        pdf_bytes = build_comparison_report_pdf(report)
        return send_file(
            io.BytesIO(pdf_bytes),
            mimetype="application/pdf",
            as_attachment=True,
            download_name=f"similarity_report_{result_id}.pdf",
        )

    return jsonify({"success": True, "report": report}), 200
