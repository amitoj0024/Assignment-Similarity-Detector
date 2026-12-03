"""Flask routes for searching, filtering, and sorting historical similarity analyses."""

from __future__ import annotations

from datetime import date

from flask import Blueprint, current_app, jsonify, request

from database.db import get_connection
from services.ranking import REVIEW_DISCLAIMER, classify_similarity, score_to_percentage

history_bp = Blueprint("history_bp", __name__)


@history_bp.route("/api/history", methods=["GET"])
def fetch_analysis_history():
    """Query stored analysis history with search, category, date range, and sorting."""
    db_path = current_app.config["DATABASE_PATH"]

    search = (request.args.get("search") or "").strip()
    category = (request.args.get("category") or "").strip()
    date_from = (request.args.get("date_from") or "").strip()
    date_to = (request.args.get("date_to") or "").strip()
    sort_by = (request.args.get("sort_by") or "date").strip().lower()
    order = (request.args.get("order") or "desc").strip().lower()

    if order not in ("asc", "desc"):
        return (
            jsonify({"success": False, "error": "'order' must be 'asc' or 'desc'."}),
            400,
        )

    if sort_by not in ("date", "similarity"):
        return (
            jsonify({"success": False, "error": "'sort_by' must be 'date' or 'similarity'."}),
            400,
        )

    where_clauses: list[str] = []
    params: list = []

    if search:
        pattern = f"%{search.lower()}%"
        where_clauses.append("(LOWER(a.filename) LIKE ? OR LOWER(b.filename) LIKE ?)")
        params.extend([pattern, pattern])

    if category and category.lower() != "all":
        normalized_cat = category.strip().lower()
        if normalized_cat not in ("high", "medium", "low"):
            return (
                jsonify(
                    {
                        "success": False,
                        "error": "'category' must be 'High', 'Medium', 'Low', or 'all'.",
                    }
                ),
                400,
            )
        where_clauses.append("LOWER(ar.similarity_category) = ?")
        params.append(normalized_cat)

    if date_from:
        try:
            parsed_from = date.fromisoformat(date_from[:10])
        except ValueError:
            return (
                jsonify({"success": False, "error": "'date_from' must be a valid YYYY-MM-DD date."}),
                400,
            )
        where_clauses.append("substr(ar.created_at, 1, 10) >= ?")
        params.append(parsed_from.isoformat())
    else:
        parsed_from = None

    if date_to:
        try:
            parsed_to = date.fromisoformat(date_to[:10])
        except ValueError:
            return (
                jsonify({"success": False, "error": "'date_to' must be a valid YYYY-MM-DD date."}),
                400,
            )
        where_clauses.append("substr(ar.created_at, 1, 10) <= ?")
        params.append(parsed_to.isoformat())
    else:
        parsed_to = None

    if parsed_from is not None and parsed_to is not None and parsed_from > parsed_to:
        return (
            jsonify({"success": False, "error": "'date_from' cannot be later than 'date_to'."}),
            400,
        )

    where_sql = f"WHERE {' AND '.join(where_clauses)}" if where_clauses else ""

    direction = "ASC" if order == "asc" else "DESC"
    if sort_by == "similarity":
        order_sql = f"ORDER BY ar.similarity_score {direction}, ar.id {direction}"
    else:
        order_sql = f"ORDER BY ar.created_at {direction}, ar.id {direction}"

    limit_param = request.args.get("limit")
    offset_param = request.args.get("offset", "0")
    limit_sql = ""
    pagination_params: list[int] = []

    if limit_param is not None and limit_param != "":
        try:
            limit_val = max(1, min(500, int(limit_param)))
            offset_val = max(0, int(offset_param))
        except ValueError:
            return (
                jsonify({"success": False, "error": "'limit' and 'offset' must be integers."}),
                400,
            )
        limit_sql = "LIMIT ? OFFSET ?"
        pagination_params = [limit_val, offset_val]

    base_from = """
        FROM analysis_results ar
        INNER JOIN assignments a ON a.id = ar.assignment_a
        INNER JOIN assignments b ON b.id = ar.assignment_b
    """

    with get_connection(db_path) as conn:
        total = int(
            conn.execute(
                f"SELECT COUNT(*) AS cnt {base_from} {where_sql}",
                params,
            ).fetchone()["cnt"]
        )

        rows = conn.execute(
            f"""
            SELECT
                ar.id,
                ar.assignment_a AS assignment_a_id,
                ar.assignment_b AS assignment_b_id,
                a.filename AS assignment_a,
                b.filename AS assignment_b,
                ar.similarity_score,
                ar.tfidf_score,
                ar.ngram_score,
                ar.similarity_category,
                ar.created_at,
                (
                    SELECT COUNT(*)
                    FROM matched_passages mp
                    WHERE mp.result_id = ar.id
                ) AS matched_passage_count
            {base_from}
            {where_sql}
            {order_sql}
            {limit_sql}
            """,
            params + pagination_params,
        ).fetchall()

    results = []
    for row in rows:
        sim_score = float(row["similarity_score"] or 0.0)
        pct = score_to_percentage(sim_score)
        cat = row["similarity_category"] or classify_similarity(
            pct,
            high_threshold=current_app.config["SIMILARITY_HIGH_THRESHOLD"],
            medium_threshold=current_app.config["SIMILARITY_MEDIUM_THRESHOLD"],
        )
        results.append(
            {
                "id": row["id"],
                "assignment_a_id": row["assignment_a_id"],
                "assignment_b_id": row["assignment_b_id"],
                "assignment_a": row["assignment_a"],
                "assignment_b": row["assignment_b"],
                "similarity_score": round(sim_score, 4),
                "similarity_percentage": pct,
                "tfidf_percentage": score_to_percentage(float(row["tfidf_score"] or 0.0)),
                "ngram_percentage": score_to_percentage(float(row["ngram_score"] or 0.0)),
                "similarity_category": cat,
                "matched_passage_count": int(row["matched_passage_count"] or 0),
                "status": "Completed",
                "created_at": row["created_at"],
            }
        )

    return (
        jsonify(
            {
                "success": True,
                "count": len(results),
                "total": total,
                "results": results,
                "filters": {
                    "search": search,
                    "category": category or "all",
                    "date_from": date_from,
                    "date_to": date_to,
                    "sort_by": sort_by,
                    "order": order,
                },
                "disclaimer": REVIEW_DISCLAIMER,
            }
        ),
        200,
    )
