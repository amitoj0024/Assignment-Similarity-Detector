"""Similarity ranking and review-category classification service.

Converts raw [0.0, 1.0] similarity scores into human-readable percentages,
classifies pairs into High / Medium / Low review indicators using configurable
thresholds, and sorts pairs from highest similarity to lowest.

Important: Categories and percentages are indicators for teacher review,
never definitive proof of plagiarism.
"""

from __future__ import annotations

from typing import Any

from config import Config
from services.similarity import PairwiseSimilarity

REVIEW_DISCLAIMER = (
    "Similarity scores are indicators for teacher review, not definitive proof of plagiarism."
)


def score_to_percentage(score: float) -> float:
    """Convert a normalized [0.0, 1.0] similarity score into a 0.0-100.0 percentage."""
    clamped = max(0.0, min(1.0, float(score)))
    return round(clamped * 100.0, 1)


def classify_similarity(
    percentage: float,
    high_threshold: float = Config.SIMILARITY_HIGH_THRESHOLD,
    medium_threshold: float = Config.SIMILARITY_MEDIUM_THRESHOLD,
) -> str:
    """Categorize a similarity percentage into High, Medium, or Low review tiers."""
    if percentage >= high_threshold:
        return "High"
    if percentage >= medium_threshold:
        return "Medium"
    return "Low"


def rank_similarity_results(
    pairs: list[PairwiseSimilarity],
    passages_by_pair: dict[tuple[Any, Any], list[dict[str, Any]]] | None = None,
    highlights_by_pair: dict[tuple[Any, Any], dict[str, Any]] | None = None,
    high_threshold: float = Config.SIMILARITY_HIGH_THRESHOLD,
    medium_threshold: float = Config.SIMILARITY_MEDIUM_THRESHOLD,
) -> list[dict[str, Any]]:
    """Format and sort pairwise similarity comparisons from highest to lowest."""
    passages_map = passages_by_pair or {}
    highlights_map = highlights_by_pair or {}

    ranked: list[dict[str, Any]] = []
    for pair in pairs:
        percentage = score_to_percentage(pair.combined_score)
        tfidf_pct = score_to_percentage(pair.tfidf_score)
        ngram_pct = score_to_percentage(pair.ngram_score)
        category = classify_similarity(
            percentage,
            high_threshold=high_threshold,
            medium_threshold=medium_threshold,
        )

        key = (pair.assignment_a_id, pair.assignment_b_id)
        matched_passages = passages_map.get(key, [])
        doc_highlights = highlights_map.get(
            key,
            {"assignment_a_highlights": [], "assignment_b_highlights": []},
        )

        ranked.append(
            {
                "assignment_a_id": pair.assignment_a_id,
                "assignment_b_id": pair.assignment_b_id,
                "assignment_a": pair.assignment_a_filename,
                "assignment_b": pair.assignment_b_filename,
                "similarity_score": round(float(pair.combined_score), 4),
                "similarity_percentage": percentage,
                "tfidf_percentage": tfidf_pct,
                "ngram_percentage": ngram_pct,
                "similarity_category": category,
                "shared_ngrams": pair.shared_ngrams,
                "matched_passages": matched_passages,
                "highlights": doc_highlights,
                "disclaimer": REVIEW_DISCLAIMER,
            }
        )

    # Highest similarity first; tie-break deterministically by filenames.
    ranked.sort(
        key=lambda row: (
            -row["similarity_percentage"],
            row["assignment_a"].lower(),
            row["assignment_b"].lower(),
        )
    )
    return ranked
