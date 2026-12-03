"""Flask routes for running pairwise assignment similarity analysis."""

from __future__ import annotations

import math

from flask import Blueprint, current_app, jsonify, request, session

from database.db import (
    get_assignments_by_ids,
    get_user_by_id,
    list_assignments,
    save_analysis_result,
)
from services.passage_matcher import (
    find_document_highlight_spans,
    find_matching_passages,
)
from services.ranking import REVIEW_DISCLAIMER, rank_similarity_results
from services.similarity import compare_assignments

analysis_bp = Blueprint("analysis_bp", __name__)


def _check_teacher_permission():
    """Verify teacher/admin role from the database whenever a user session is active."""
    user_id = session.get("user_id")
    if user_id is None:
        return None
    user = get_user_by_id(int(user_id), db_path=current_app.config["DATABASE_PATH"])
    if user is None or user.get("role") not in ("teacher", "admin"):
        return (
            jsonify(
                {
                    "success": False,
                    "error": "Forbidden: teacher permission is required to run analysis.",
                }
            ),
            403,
        )
    return None


@analysis_bp.route("/api/analyze", methods=["POST"])
def analyze_assignments():
    """Run preprocessing, TF-IDF + Cosine + N-gram similarity, passage matching, and ranking."""
    auth_error = _check_teacher_permission()
    if auth_error is not None:
        return auth_error

    db_path = current_app.config["DATABASE_PATH"]
    raw_payload = request.get_json(silent=True)
    if raw_payload is not None and not isinstance(raw_payload, dict):
        return (
            jsonify({"success": False, "error": "Request body must be a JSON object."}),
            400,
        )
    payload = raw_payload or {}

    assignment_ids = payload.get("assignment_ids")
    if assignment_ids is not None:
        if not isinstance(assignment_ids, list) or not all(
            isinstance(aid, int) and not isinstance(aid, bool) for aid in assignment_ids
        ):
            return (
                jsonify(
                    {
                        "success": False,
                        "error": "'assignment_ids' must be a list of integer assignment IDs.",
                    }
                ),
                400,
            )
        unique_ids = list(dict.fromkeys(assignment_ids))
        assignments = get_assignments_by_ids(unique_ids, db_path=db_path)
    else:
        assignments = list_assignments(db_path=db_path)

    if len(assignments) < 2:
        return (
            jsonify(
                {
                    "success": False,
                    "error": "At least 2 uploaded assignments are required to run similarity analysis.",
                }
            ),
            400,
        )

    # Read optional analysis tuning parameters safely with config defaults.
    raw_min_words = payload.get("min_words")
    if raw_min_words is None:
        min_words = 0
    else:
        if isinstance(raw_min_words, bool):
            return (
                jsonify({"success": False, "error": "'min_words' must be a non-negative integer."}),
                400,
            )
        try:
            min_words = int(raw_min_words)
            if min_words < 0:
                raise ValueError
        except (TypeError, ValueError):
            return (
                jsonify({"success": False, "error": "'min_words' must be a non-negative integer."}),
                400,
            )

    raw_passage = payload.get("passage_threshold")
    raw_high = payload.get("high_threshold")
    raw_medium = payload.get("medium_threshold")

    if any(isinstance(v, bool) for v in (raw_passage, raw_high, raw_medium)):
        return (
            jsonify({"success": False, "error": "Threshold parameters must be valid numbers."}),
            400,
        )

    try:
        passage_threshold = float(
            current_app.config["PASSAGE_SIMILARITY_THRESHOLD"]
            if raw_passage is None
            else raw_passage
        )
        high_threshold = float(
            current_app.config["SIMILARITY_HIGH_THRESHOLD"]
            if raw_high is None
            else raw_high
        )
        medium_threshold = float(
            current_app.config["SIMILARITY_MEDIUM_THRESHOLD"]
            if raw_medium is None
            else raw_medium
        )
    except (TypeError, ValueError):
        return (
            jsonify({"success": False, "error": "Threshold parameters must be valid numbers."}),
            400,
        )

    if not all(math.isfinite(v) for v in (passage_threshold, high_threshold, medium_threshold)):
        return (
            jsonify({"success": False, "error": "Threshold parameters must be finite numbers."}),
            400,
        )

    if not (0.0 <= passage_threshold <= 1.0):
        return (
            jsonify(
                {"success": False, "error": "'passage_threshold' must be between 0.0 and 1.0."}
            ),
            400,
        )

    if not (0.0 <= medium_threshold < high_threshold <= 100.0):
        return (
            jsonify(
                {
                    "success": False,
                    "error": "'medium_threshold' must be between 0 and 'high_threshold' (max 100).",
                }
            ),
            400,
        )

    # 1. Run pairwise TF-IDF + Cosine + N-gram similarity engine.
    comparison = compare_assignments(assignments, min_words=min_words)
    raw_pairs = comparison["pairs"]
    unscored = comparison["unscored_assignments"]

    # Map assignment ID -> original text for passage matching & highlights.
    text_by_id = {item["id"]: item["extracted_text"] for item in assignments}

    passages_by_pair = {}
    highlights_by_pair = {}

    # 2. Run passage-level matching and document highlight extraction per pair.
    for pair in raw_pairs:
        text_a = text_by_id.get(pair.assignment_a_id, "")
        text_b = text_by_id.get(pair.assignment_b_id, "")

        matched = find_matching_passages(text_a, text_b, threshold=passage_threshold)
        doc_highlights = find_document_highlight_spans(
            text_a, text_b, matched_passages=matched
        )

        key = (pair.assignment_a_id, pair.assignment_b_id)
        passages_by_pair[key] = matched
        highlights_by_pair[key] = doc_highlights

    # 3. Rank pairs from highest to lowest similarity & categorize.
    ranked_results = rank_similarity_results(
        pairs=raw_pairs,
        passages_by_pair=passages_by_pair,
        highlights_by_pair=highlights_by_pair,
        high_threshold=high_threshold,
        medium_threshold=medium_threshold,
    )

    # 4. Persist results & matched passages in SQLite and attach database IDs.
    for item in ranked_results:
        result_id = save_analysis_result(
            assignment_a_id=item["assignment_a_id"],
            assignment_b_id=item["assignment_b_id"],
            similarity_score=item["similarity_score"],
            tfidf_score=round(item["tfidf_percentage"] / 100.0, 4),
            ngram_score=round(item["ngram_percentage"] / 100.0, 4),
            similarity_category=item["similarity_category"],
            matched_passages=item["matched_passages"],
            db_path=db_path,
        )
        item["id"] = result_id
        item["assignment_a_text"] = text_by_id.get(item["assignment_a_id"], "")
        item["assignment_b_text"] = text_by_id.get(item["assignment_b_id"], "")

    return (
        jsonify(
            {
                "success": True,
                "message": "Analysis completed successfully",
                "analyzed_count": len(assignments) - len(unscored),
                "pair_count": len(ranked_results),
                "results": ranked_results,
                "unscored_assignments": unscored,
                "disclaimer": REVIEW_DISCLAIMER,
            }
        ),
        200,
    )
