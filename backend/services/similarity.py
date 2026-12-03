"""Modular assignment similarity detection engine.

Combines:
1. TF-IDF Vectorization + Cosine Similarity (Scikit-learn) on preprocessed tokens
   to capture topical and vocabulary overlap.
2. Word N-gram phrase matching (default 4-grams) on normalized original wording
   to detect shared multi-word phrases.

Guarantees unique pairwise comparisons (i < j): never compares an assignment
with itself and never generates duplicate reversed pairs.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity

from services.preprocessing import clean_basic_text, preprocess_text


@dataclass
class PairwiseSimilarity:
    """Raw similarity metrics for a single unique pair of assignments."""

    assignment_a_id: Any
    assignment_b_id: Any
    assignment_a_filename: str
    assignment_b_filename: str
    tfidf_score: float
    ngram_score: float
    combined_score: float
    shared_ngrams: list[str] = field(default_factory=list)


def compute_tfidf_cosine_matrix(preprocessed_texts: list[str]) -> list[list[float]]:
    """Compute an N x N pairwise cosine similarity matrix using Scikit-learn TF-IDF.

    Handles empty corpora and documents with empty preprocessed text safely
    without raising ValueError('empty vocabulary').
    """
    n_docs = len(preprocessed_texts)
    if n_docs == 0:
        return []

    non_empty_indices = [i for i, txt in enumerate(preprocessed_texts) if txt.strip()]
    matrix = [[0.0 for _ in range(n_docs)] for _ in range(n_docs)]

    if not non_empty_indices:
        return matrix

    non_empty_texts = [preprocessed_texts[i] for i in non_empty_indices]

    vectorizer = TfidfVectorizer(
        ngram_range=(1, 2),
        sublinear_tf=True,
        token_pattern=r"(?u)\b\w+\b",
    )

    try:
        tfidf_matrix = vectorizer.fit_transform(non_empty_texts)
    except ValueError:
        return matrix

    sim_submatrix = cosine_similarity(tfidf_matrix)

    for sub_i, orig_i in enumerate(non_empty_indices):
        for sub_j, orig_j in enumerate(non_empty_indices):
            # Clamp minor floating-point overshoot (e.g. 1.0000000000000002) to [0, 1].
            score = float(sim_submatrix[sub_i, sub_j])
            matrix[orig_i][orig_j] = max(0.0, min(1.0, score))

    return matrix


def extract_word_ngrams(text: str, n: int = 4) -> list[tuple[str, ...]]:
    """Extract contiguous n-word tuples from normalized text (preserving phrasing)."""
    cleaned = clean_basic_text(text)
    if not cleaned:
        return []
    words = cleaned.split()
    if len(words) < n or n <= 0:
        return []
    return [tuple(words[i : i + n]) for i in range(len(words) - n + 1)]


def compute_ngram_similarity(
    text_a: str,
    text_b: str,
    n: int = 4,
) -> tuple[float, list[str]]:
    """Calculate Jaccard similarity of shared word N-grams between two documents.

    Returns:
        Tuple of (score in [0.0, 1.0], sorted list of unique shared N-gram phrases).
    """
    words_a = clean_basic_text(text_a).split()
    words_b = clean_basic_text(text_b).split()

    if not words_a or not words_b:
        return 0.0, []

    # If both documents are shorter than n words (e.g., short test strings),
    # fall back to the shortest available phrase length so short comparisons still work.
    effective_n = min(n, len(words_a), len(words_b))
    if effective_n <= 0:
        return 0.0, []

    ngrams_a = set(extract_word_ngrams(text_a, n=effective_n))
    ngrams_b = set(extract_word_ngrams(text_b, n=effective_n))

    if not ngrams_a or not ngrams_b:
        return 0.0, []

    intersection = ngrams_a & ngrams_b
    union = ngrams_a | ngrams_b

    score = len(intersection) / len(union) if union else 0.0
    shared_phrases = sorted(" ".join(gram) for gram in intersection)
    return max(0.0, min(1.0, score)), shared_phrases


def combine_similarity_scores(
    tfidf_score: float,
    ngram_score: float,
    tfidf_weight: float = 0.70,
    ngram_weight: float = 0.30,
) -> float:
    """Combine TF-IDF cosine similarity and N-gram overlap into a single score.

    Keeping this calculation isolated makes it easy to tune weights or plug in
    alternative similarity metrics in the future.
    """
    total_weight = tfidf_weight + ngram_weight
    if total_weight <= 0:
        return 0.0

    combined = (
        (tfidf_score * tfidf_weight) + (ngram_score * ngram_weight)
    ) / total_weight
    return max(0.0, min(1.0, combined))


def compare_assignments(
    assignments: list[dict[str, Any]],
    min_words: int = 0,
    ngram_size: int = 4,
    tfidf_weight: float = 0.70,
    ngram_weight: float = 0.30,
) -> dict[str, Any]:
    """Compare every unique pair of assignments and return raw similarity results.

    Args:
        assignments: List of dicts with keys `id`, `filename`, and `extracted_text`.
        min_words: Optional minimum word threshold; files below this are placed in
            `unscored_assignments` instead of generating noisy comparisons.
        ngram_size: Phrase length for N-gram matching (default: 4 words).
        tfidf_weight: Weight of TF-IDF cosine similarity in the combined score.
        ngram_weight: Weight of N-gram phrase overlap in the combined score.

    Returns:
        Dict with keys:
            - `pairs`: list[PairwiseSimilarity] for every unique (i < j) pair
            - `unscored_assignments`: list of dicts for skipped/short files
    """
    eligible: list[dict[str, Any]] = []
    unscored: list[dict[str, Any]] = []

    for item in assignments:
        text = item.get("extracted_text") or ""
        preprocessed = preprocess_text(text)

        if min_words > 0 and preprocessed.word_count < min_words:
            unscored.append(
                {
                    "id": item.get("id"),
                    "filename": item.get("filename", "untitled.txt"),
                    "word_count": preprocessed.word_count,
                    "reason": f"empty or under {min_words} words",
                }
            )
            continue

        eligible.append(
            {
                "id": item.get("id"),
                "filename": item.get("filename", "untitled.txt"),
                "original_text": preprocessed.original_text,
                "cleaned_text": preprocessed.cleaned_text,
                "word_count": preprocessed.word_count,
            }
        )

    cleaned_corpus = [doc["cleaned_text"] for doc in eligible]
    tfidf_matrix = compute_tfidf_cosine_matrix(cleaned_corpus)

    pairs: list[PairwiseSimilarity] = []

    # Strictly iterate i < j so no assignment is compared with itself or duplicated.
    for i in range(len(eligible)):
        for j in range(i + 1, len(eligible)):
            doc_a = eligible[i]
            doc_b = eligible[j]

            tfidf_score = tfidf_matrix[i][j]
            ngram_score, shared_ngrams = compute_ngram_similarity(
                doc_a["original_text"],
                doc_b["original_text"],
                n=ngram_size,
            )
            combined_score = combine_similarity_scores(
                tfidf_score,
                ngram_score,
                tfidf_weight=tfidf_weight,
                ngram_weight=ngram_weight,
            )

            pairs.append(
                PairwiseSimilarity(
                    assignment_a_id=doc_a["id"],
                    assignment_b_id=doc_b["id"],
                    assignment_a_filename=doc_a["filename"],
                    assignment_b_filename=doc_b["filename"],
                    tfidf_score=round(tfidf_score, 4),
                    ngram_score=round(ngram_score, 4),
                    combined_score=round(combined_score, 4),
                    shared_ngrams=shared_ngrams[:25],
                )
            )

    return {
        "pairs": pairs,
        "unscored_assignments": unscored,
    }
