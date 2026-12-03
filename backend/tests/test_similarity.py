"""Unit tests for NLP preprocessing, similarity engine, passage matching, and ranking."""

from __future__ import annotations

import pytest

from services.passage_matcher import (
    find_document_highlight_spans,
    find_matching_passages,
    split_into_paragraphs,
    split_into_sentences,
)
from services.preprocessing import preprocess_text
from services.ranking import classify_similarity, rank_similarity_results, score_to_percentage
from services.similarity import (
    compare_assignments,
    compute_ngram_similarity,
    compute_tfidf_cosine_matrix,
)


# ---------------------------------------------------------------------------
# Preprocessing Tests
# ---------------------------------------------------------------------------


def test_preprocess_preserves_original_and_cleans_tokens():
    raw = "Stacks are LINEAR data structures! Elements are added, and removed."
    result = preprocess_text(raw)

    assert result.original_text == raw
    assert result.word_count == 10
    assert "!" not in result.cleaned_text
    assert "," not in result.cleaned_text
    # Stopwords removed & lemmatized ("stacks" -> "stack", "elements" -> "element")
    assert "are" not in result.tokens
    assert "and" not in result.tokens
    assert "stack" in result.tokens
    assert "element" in result.tokens
    assert "linear" in result.tokens


def test_preprocess_handles_empty_and_short_documents_safely():
    empty = preprocess_text("")
    assert empty.original_text == ""
    assert empty.cleaned_text == ""
    assert empty.tokens == []
    assert empty.word_count == 0

    punct_only = preprocess_text("!!! ... ???   ")
    assert punct_only.cleaned_text == ""
    assert punct_only.tokens == []

    short_stopword = preprocess_text("the and")
    assert short_stopword.tokens == ["the", "and"]
    assert short_stopword.word_count == 2


# ---------------------------------------------------------------------------
# Similarity Engine Tests (TF-IDF + Cosine + N-grams)
# ---------------------------------------------------------------------------


def test_identical_assignments_score_near_100_percent():
    text = (
        "A stack is a linear data structure that follows the last in first out principle. "
        "Elements are added and removed only from the top. Stacks are used in function calls."
    )
    assignments = [
        {"id": 1, "filename": "student1.txt", "extracted_text": text},
        {"id": 2, "filename": "student2.txt", "extracted_text": text},
    ]

    output = compare_assignments(assignments)
    assert len(output["pairs"]) == 1
    pair = output["pairs"][0]

    assert pair.tfidf_score == pytest.approx(1.0, abs=0.01)
    assert pair.ngram_score == pytest.approx(1.0, abs=0.01)
    assert pair.combined_score == pytest.approx(1.0, abs=0.01)
    assert len(pair.shared_ngrams) > 0


def test_completely_different_assignments_score_zero():
    assignments = [
        {
            "id": 1,
            "filename": "biology.txt",
            "extracted_text": "Photosynthesis converts sunlight into chemical energy inside plant chloroplasts.",
        },
        {
            "id": 2,
            "filename": "networks.txt",
            "extracted_text": "Routing protocols exchange packet forwarding tables between autonomous internet gateways.",
        },
    ]

    output = compare_assignments(assignments)
    assert len(output["pairs"]) == 1
    pair = output["pairs"][0]

    assert pair.tfidf_score == 0.0
    assert pair.ngram_score == 0.0
    assert pair.combined_score == 0.0
    assert pair.shared_ngrams == []


def test_multiple_assignments_generate_only_unique_pairs():
    assignments = [
        {"id": 1, "filename": "a.txt", "extracted_text": "Stack uses last in first out ordering for elements."},
        {"id": 2, "filename": "b.txt", "extracted_text": "Stack uses last in first out ordering for undo operations."},
        {"id": 3, "filename": "c.txt", "extracted_text": "Queue uses first in first out scheduling for printer jobs."},
        {"id": 4, "filename": "d.txt", "extracted_text": "Binary trees organize hierarchical parent and child nodes."},
    ]

    output = compare_assignments(assignments)
    pairs = output["pairs"]

    # For 4 documents, unique pairs = 4 * 3 / 2 = 6
    assert len(pairs) == 6

    pair_ids = [(p.assignment_a_id, p.assignment_b_id) for p in pairs]
    # No self-comparisons
    assert all(a != b for a, b in pair_ids)
    # No duplicate or reversed pairs
    normalized_set = {tuple(sorted(pair)) for pair in pair_ids}
    assert len(normalized_set) == 6


def test_min_words_filters_short_or_empty_assignments_to_unscored():
    assignments = [
        {
            "id": 1,
            "filename": "asha.txt",
            "extracted_text": "A stack is a linear data structure that follows the last in first out principle.",
        },
        {
            "id": 2,
            "filename": "ravi.txt",
            "extracted_text": "A stack is a linear data structure following the last in first out rule closely.",
        },
        {"id": 3, "filename": "sara.txt", "extracted_text": "Too short"},
        {"id": 4, "filename": "vikram.txt", "extracted_text": ""},
    ]

    output = compare_assignments(assignments, min_words=12)
    assert len(output["pairs"]) == 1
    unscored_names = [u["filename"] for u in output["unscored_assignments"]]
    assert unscored_names == ["sara.txt", "vikram.txt"]


def test_tfidf_and_ngram_handle_empty_inputs():
    assert compute_tfidf_cosine_matrix([]) == []
    assert compute_tfidf_cosine_matrix(["", ""]) == [[0.0, 0.0], [0.0, 0.0]]
    score, shared = compute_ngram_similarity("", "some text here")
    assert score == 0.0
    assert shared == []


# ---------------------------------------------------------------------------
# Passage Matching Tests
# ---------------------------------------------------------------------------


def test_passage_matcher_identifies_matching_sentences_and_highlights():
    text_a = (
        "A stack is a linear data structure that follows the last in first out principle. "
        "Elements are added and removed only from the top. "
        "Stacks are used in function calls and undo features."
    )
    text_b = (
        "In a stack the newest item leaves first. "
        "Elements are added and removed only from the top, much like a pile of plates in a canteen."
    )

    assert len(split_into_paragraphs(text_a)) == 1
    assert len(split_into_sentences(text_a)) == 3

    matches = find_matching_passages(text_a, text_b, threshold=0.55)
    assert len(matches) >= 1
    top = matches[0]
    assert "Elements are added and removed only from the top" in top["passage_a"]
    assert "Elements are added and removed only from the top" in top["passage_b"]
    assert top["similarity_score"] >= 0.55
    assert len(top["highlights"]["passage_a_highlights"]) >= 1

    doc_highlights = find_document_highlight_spans(text_a, text_b, matched_passages=matches)
    assert len(doc_highlights["assignment_a_highlights"]) >= 1
    assert len(doc_highlights["assignment_b_highlights"]) >= 1


# ---------------------------------------------------------------------------
# Similarity Ranking Tests
# ---------------------------------------------------------------------------


def test_ranking_sorts_descending_and_applies_categories():
    assignments = [
        {
            "id": 1,
            "filename": "asha.txt",
            "extracted_text": (
                "A stack is a linear data structure that follows the last in first out principle. "
                "Elements are added and removed only from the top. "
                "Stacks are used in function calls and undo features."
            ),
        },
        {
            "id": 2,
            "filename": "ravi.txt",
            "extracted_text": (
                "A stack is a linear data structure that follows the last in first out principle. "
                "Elements are added and removed only from the top. "
                "Stacks are used in function calls and undo features."
            ),
        },
        {
            "id": 3,
            "filename": "john.txt",
            "extracted_text": (
                "A queue serves requests in arrival order. The first element inserted is the "
                "first one removed, which suits printer jobs and task scheduling in operating systems."
            ),
        },
    ]

    raw = compare_assignments(assignments)
    ranked = rank_similarity_results(raw["pairs"], high_threshold=75.0, medium_threshold=40.0)

    assert len(ranked) == 3
    assert ranked[0]["similarity_percentage"] >= ranked[1]["similarity_percentage"]
    assert ranked[1]["similarity_percentage"] >= ranked[2]["similarity_percentage"]
    assert ranked[0]["similarity_category"] == "High"
    assert ranked[-1]["similarity_category"] == "Low"
    assert score_to_percentage(0.855) == 85.5
    assert classify_similarity(80.0, 75.0, 40.0) == "High"
    assert classify_similarity(55.0, 75.0, 40.0) == "Medium"
    assert classify_similarity(10.0, 75.0, 40.0) == "Low"
