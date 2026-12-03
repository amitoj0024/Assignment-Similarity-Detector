"""Passage-level comparison and highlight detection using Python difflib.

Splits assignments into paragraphs and sentences, compares passages between two
submissions using SequenceMatcher, and returns:
- Original text of both matching passages
- Passage-level similarity score & percentage
- Highlighted matching character spans for both passages and full documents

This ensures teachers can see *why* two submissions were flagged instead of
relying only on a single document-level number.
"""

from __future__ import annotations

import difflib
import re
from typing import Any

import nltk
from nltk.tokenize import sent_tokenize

from config import Config

if Config.NLTK_DATA_DIR not in nltk.data.path:
    nltk.data.path.insert(0, Config.NLTK_DATA_DIR)

_PARAGRAPH_SPLIT_RE = re.compile(r"\n\s*\n+")
_WORD_SPAN_RE = re.compile(r"[a-zA-Z0-9]+")


def split_into_paragraphs(text: str | None) -> list[str]:
    """Split text into non-empty paragraphs separated by blank lines."""
    if not text or not text.strip():
        return []
    return [p.strip() for p in _PARAGRAPH_SPLIT_RE.split(text.strip()) if p.strip()]


def split_into_sentences(text: str | None) -> list[str]:
    """Split text into clean original sentences using NLTK Punkt tokenizer (with regex fallback)."""
    if not text or not text.strip():
        return []
    sentences: list[str] = []
    for paragraph in split_into_paragraphs(text):
        try:
            parts = sent_tokenize(paragraph)
        except LookupError:
            parts = re.split(r"(?<=[.!?])\s+", paragraph)
        for sent in parts:
            cleaned = sent.strip()
            if cleaned:
                sentences.append(cleaned)
    return sentences


def extract_passages(text: str | None) -> list[str]:
    """Extract comparable passages (sentences; falls back to paragraphs if needed)."""
    sentences = split_into_sentences(text)
    if sentences:
        return sentences
    return split_into_paragraphs(text)


def _tokenize_words_for_diff(text: str) -> list[str]:
    """Extract lowercase word tokens so SequenceMatcher compares actual words, not stray letters."""
    return [m.group(0).lower() for m in _WORD_SPAN_RE.finditer(text)]


def compute_matching_segments(
    text_a: str,
    text_b: str,
    min_match_chars: int = 8,
) -> dict[str, list[dict[str, Any]]]:
    """Find matching contiguous substrings between two original passages via difflib.

    Returns exact character spans (`start`, `end`, `text`) in both original
    passages so the frontend can highlight matching sections accurately.
    """
    if not text_a or not text_b:
        return {"passage_a_highlights": [], "passage_b_highlights": []}

    # Build character-level lowercase lists of identical length to original text
    # so SequenceMatcher indices always map 1:1 even for multi-char Unicode lowercase expansions.
    lower_a = [ch.lower() for ch in text_a]
    lower_b = [ch.lower() for ch in text_b]
    matcher = difflib.SequenceMatcher(None, lower_a, lower_b, autojunk=False)

    highlights_a: list[dict[str, Any]] = []
    highlights_b: list[dict[str, Any]] = []

    for block in matcher.get_matching_blocks():
        if block.size < min_match_chars:
            continue
        snippet_a = text_a[block.a : block.a + block.size]
        snippet_b = text_b[block.b : block.b + block.size]
        if not snippet_a.strip():
            continue

        highlights_a.append(
            {
                "start": block.a,
                "end": block.a + block.size,
                "text": snippet_a,
            }
        )
        highlights_b.append(
            {
                "start": block.b,
                "end": block.b + block.size,
                "text": snippet_b,
            }
        )

    return {
        "passage_a_highlights": highlights_a,
        "passage_b_highlights": highlights_b,
    }


def _merge_spans(spans: list[tuple[int, int]]) -> list[tuple[int, int]]:
    """Merge overlapping or directly adjacent (start, end) character spans."""
    if not spans:
        return []
    sorted_spans = sorted(spans, key=lambda s: (s[0], s[1]))
    merged: list[tuple[int, int]] = [sorted_spans[0]]
    for start, end in sorted_spans[1:]:
        prev_start, prev_end = merged[-1]
        if start <= prev_end + 1:
            merged[-1] = (prev_start, max(prev_end, end))
        else:
            merged.append((start, end))
    return merged


def find_document_highlight_spans(
    text_a: str,
    text_b: str,
    ngram_size: int = 4,
    matched_passages: list[dict[str, Any]] | None = None,
) -> dict[str, list[dict[str, Any]]]:
    """Locate character spans to highlight inside the full original texts A and B.

    Combines shared contiguous N-word phrases with high-similarity matched
    passages so teachers see exact overlapping parts directly in the full text.
    """
    if not text_a or not text_b:
        return {"assignment_a_highlights": [], "assignment_b_highlights": []}

    words_a = [(m.group(0).lower(), m.start(), m.end()) for m in _WORD_SPAN_RE.finditer(text_a)]
    words_b = [(m.group(0).lower(), m.start(), m.end()) for m in _WORD_SPAN_RE.finditer(text_b)]

    spans_a: list[tuple[int, int]] = []
    spans_b: list[tuple[int, int]] = []

    effective_n = min(ngram_size, len(words_a), len(words_b))
    if effective_n >= 3:
        grams_b: dict[tuple[str, ...], list[tuple[int, int]]] = {}
        for idx in range(len(words_b) - effective_n + 1):
            key = tuple(w[0] for w in words_b[idx : idx + effective_n])
            char_span = (words_b[idx][1], words_b[idx + effective_n - 1][2])
            grams_b.setdefault(key, []).append(char_span)

        for idx in range(len(words_a) - effective_n + 1):
            key = tuple(w[0] for w in words_a[idx : idx + effective_n])
            if key in grams_b:
                spans_a.append((words_a[idx][1], words_a[idx + effective_n - 1][2]))
                spans_b.extend(grams_b[key])

    # Also highlight all occurrences of sentences flagged by passage-level SequenceMatcher.
    if matched_passages:
        for item in matched_passages:
            pa = item.get("passage_a", "")
            pb = item.get("passage_b", "")
            if pa:
                start_a = 0
                while True:
                    pos_a = text_a.find(pa, start_a)
                    if pos_a == -1:
                        break
                    spans_a.append((pos_a, pos_a + len(pa)))
                    start_a = pos_a + len(pa)
            if pb:
                start_b = 0
                while True:
                    pos_b = text_b.find(pb, start_b)
                    if pos_b == -1:
                        break
                    spans_b.append((pos_b, pos_b + len(pb)))
                    start_b = pos_b + len(pb)

    merged_a = [
        {"start": s, "end": e, "text": text_a[s:e]}
        for s, e in _merge_spans(spans_a)
    ]
    merged_b = [
        {"start": s, "end": e, "text": text_b[s:e]}
        for s, e in _merge_spans(spans_b)
    ]

    return {
        "assignment_a_highlights": merged_a,
        "assignment_b_highlights": merged_b,
    }


def find_matching_passages(
    text_a: str | None,
    text_b: str | None,
    threshold: float = Config.PASSAGE_SIMILARITY_THRESHOLD,
    max_matches: int = 20,
) -> list[dict[str, Any]]:
    """Identify matching or highly similar passages between two original texts.

    Compares sentence-level passages (falling back to paragraphs) using Python's
    `difflib.SequenceMatcher` and returns pairs meeting `threshold`, sorted by
    highest passage similarity first.
    """
    passages_a = extract_passages(text_a)
    passages_b = extract_passages(text_b)

    if not passages_a or not passages_b:
        return []

    matches: list[dict[str, Any]] = []
    seen_pairs: set[tuple[str, str]] = set()

    for idx_a, pa in enumerate(passages_a):
        words_a = _tokenize_words_for_diff(pa)
        if len(words_a) < 3:
            continue

        best_match: dict[str, Any] | None = None
        best_ratio = 0.0

        for idx_b, pb in enumerate(passages_b):
            words_b = _tokenize_words_for_diff(pb)
            if len(words_b) < 3:
                continue

            ratio = difflib.SequenceMatcher(None, words_a, words_b, autojunk=False).ratio()
            if ratio >= threshold and ratio > best_ratio:
                best_ratio = ratio
                segments = compute_matching_segments(pa, pb)
                best_match = {
                    "passage_a": pa,
                    "passage_b": pb,
                    "passage_a_index": idx_a,
                    "passage_b_index": idx_b,
                    "similarity_score": round(ratio, 4),
                    "similarity_percentage": round(ratio * 100.0, 1),
                    "highlights": segments,
                }

        if best_match:
            dedupe_key = (best_match["passage_a"], best_match["passage_b"])
            if dedupe_key not in seen_pairs:
                seen_pairs.add(dedupe_key)
                matches.append(best_match)

    matches.sort(key=lambda item: item["similarity_score"], reverse=True)
    return matches[:max_matches]
