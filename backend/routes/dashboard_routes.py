"""Flask routes providing real SQLite-backed dashboard analytics and activity feeds."""

from __future__ import annotations

from flask import Blueprint, current_app, jsonify

from database.db import get_connection
from services.ranking import REVIEW_DISCLAIMER, classify_similarity, score_to_percentage

dashboard_bp = Blueprint("dashboard_bp", __name__)


def _build_dashboard_payload(db_path: str, high_threshold: float, medium_threshold: float) -> dict:
    """Aggregate live statistics, distribution, recent analyses, top matches, and activity."""
    with get_connection(db_path) as conn:
        total_assignments = int(
            conn.execute("SELECT COUNT(*) AS cnt FROM assignments").fetchone()["cnt"]
        )

        result_rows = conn.execute(
            """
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
            FROM analysis_results ar
            INNER JOIN assignments a ON a.id = ar.assignment_a
            INNER JOIN assignments b ON b.id = ar.assignment_b
            ORDER BY ar.created_at DESC, ar.id DESC
            """
        ).fetchall()

        recent_uploads = conn.execute(
            """
            SELECT id, filename, uploaded_at
            FROM assignments
            ORDER BY uploaded_at DESC, id DESC
            LIMIT 10
            """
        ).fetchall()

    formatted_results = []
    high_count = 0
    medium_count = 0
    low_count = 0
    total_pct = 0.0

    for row in result_rows:
        sim_score = float(row["similarity_score"] or 0.0)
        pct = score_to_percentage(sim_score)
        category = row["similarity_category"] or classify_similarity(
            pct,
            high_threshold=high_threshold,
            medium_threshold=medium_threshold,
        )
        cat_lower = category.strip().lower()
        if cat_lower == "high":
            high_count += 1
        elif cat_lower == "medium":
            medium_count += 1
        else:
            low_count += 1

        total_pct += pct
        formatted_results.append(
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
                "similarity_category": category,
                "matched_passage_count": int(row["matched_passage_count"] or 0),
                "status": "Completed",
                "created_at": row["created_at"],
            }
        )

    total_analyses = len(formatted_results)
    avg_similarity = round(total_pct / total_analyses, 2) if total_analyses > 0 else 0.0

    recent_analyses = formatted_results[:10]
    top_matches = sorted(
        formatted_results,
        key=lambda item: (item["similarity_score"], item["id"]),
        reverse=True,
    )[:5]

    activity: list[dict] = []
    for u in recent_uploads:
        activity.append(
            {
                "id": f"upload-{u['id']}",
                "type": "upload",
                "title": f"Uploaded {u['filename']}",
                "description": "Student assignment uploaded and text extracted.",
                "timestamp": u["uploaded_at"],
                "reference_id": u["id"],
            }
        )

    for r in recent_analyses:
        activity.append(
            {
                "id": f"analysis-{r['id']}",
                "type": "analysis",
                "title": f"Compared {r['assignment_a']} vs {r['assignment_b']}",
                "description": f"{r['similarity_percentage']}% similarity ({r['similarity_category']})",
                "timestamp": r["created_at"],
                "reference_id": r["id"],
                "similarity_category": r["similarity_category"],
            }
        )

    activity.sort(key=lambda item: item["timestamp"] or "", reverse=True)

    return {
        "stats": {
            "total_assignments": total_assignments,
            "total_analyses": total_analyses,
            "high_similarity_cases": high_count,
            "medium_similarity_cases": medium_count,
            "low_similarity_cases": low_count,
            "average_similarity": avg_similarity,
        },
        "distribution": {
            "low": low_count,
            "medium": medium_count,
            "high": high_count,
            "chart_data": [
                {"name": "Low", "value": low_count, "color": "#16A34A"},
                {"name": "Medium", "value": medium_count, "color": "#F59E0B"},
                {"name": "High", "value": high_count, "color": "#DC2626"},
            ],
        },
        "recent_analyses": recent_analyses,
        "top_matches": top_matches,
        "recent_activity": activity[:12],
        "disclaimer": REVIEW_DISCLAIMER,
    }


@dashboard_bp.route("/api/dashboard", methods=["GET"])
@dashboard_bp.route("/api/dashboard/stats", methods=["GET"])
def get_dashboard_overview():
    """Return real aggregated dashboard metrics, charts, and activity feeds."""
    payload = _build_dashboard_payload(
        db_path=current_app.config["DATABASE_PATH"],
        high_threshold=current_app.config["SIMILARITY_HIGH_THRESHOLD"],
        medium_threshold=current_app.config["SIMILARITY_MEDIUM_THRESHOLD"],
    )
    return jsonify({"success": True, **payload}), 200
