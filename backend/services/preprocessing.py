"""NLP text preprocessing pipeline for student assignments.

Performs:
1. Lowercase conversion
2. Punctuation removal
3. Extra whitespace normalization
4. NLTK tokenization
5. English stopword removal
6. WordNet lemmatization

Always preserves the original text separately so passage matching and teacher
reports can display the exact sentences submitted by students.
"""

from __future__ import annotations

import re
import string
from dataclasses import dataclass
from functools import lru_cache

import nltk
from nltk.corpus import stopwords
from nltk.stem import WordNetLemmatizer
from nltk.tokenize import word_tokenize

from config import Config

# Ensure NLTK searches the project's local nltk_data folder first.
if Config.NLTK_DATA_DIR not in nltk.data.path:
    nltk.data.path.insert(0, Config.NLTK_DATA_DIR)

# Precompiled regexes for speed and clarity.
_PUNCTUATION_TABLE = str.maketrans(string.punctuation, " " * len(string.punctuation))
_WHITESPACE_RE = re.compile(r"\s+")
_WORD_RE = re.compile(r"\b[a-zA-Z0-9]+\b")


@dataclass
class PreprocessedDocument:
    """Holds both the preserved original text and the normalized NLP output."""

    original_text: str
    cleaned_text: str
    tokens: list[str]
    word_count: int


_FALLBACK_STOPWORDS: frozenset[str] = frozenset(
    {
        "a", "an", "and", "are", "as", "at", "be", "by", "for", "from", "has",
        "he", "in", "is", "it", "its", "of", "on", "that", "the", "to", "was",
        "were", "will", "with", "this", "these", "those", "or", "but", "not",
        "they", "their", "them", "we", "our", "you", "your", "i", "my", "me",
    }
)


@lru_cache(maxsize=1)
def _get_english_stopwords() -> frozenset[str]:
    """Load and cache the NLTK English stopword set, with built-in fallback."""
    try:
        return frozenset(stopwords.words("english"))
    except LookupError:
        return _FALLBACK_STOPWORDS


@lru_cache(maxsize=1)
def _get_lemmatizer() -> WordNetLemmatizer:
    """Create and cache a WordNet lemmatizer instance."""
    return WordNetLemmatizer()


def count_words(text: str | None) -> int:
    """Count alphanumeric words in the original submission text."""
    if not text or not text.strip():
        return 0
    return len(_WORD_RE.findall(text))


def normalize_whitespace(text: str) -> str:
    """Collapse repeated spaces, tabs, and newlines into single spaces."""
    return _WHITESPACE_RE.sub(" ", text).strip()


def clean_basic_text(text: str | None) -> str:
    """Lowercase text, replace punctuation with spaces, and normalize whitespace."""
    if not text:
        return ""
    lowered = text.lower()
    without_punct = lowered.translate(_PUNCTUATION_TABLE)
    return normalize_whitespace(without_punct)


def preprocess_text(
    text: str | None,
    remove_stopwords: bool = True,
    lemmatize: bool = True,
) -> PreprocessedDocument:
    """Run the full NLP preprocessing pipeline while preserving original text.

    Safely handles None, empty strings, punctuation-only strings, and very short
    documents (falling back to non-stopword tokens if all tokens were stopwords
    so short inputs don't unexpectedly lose all content unless truly empty).
    """
    original = text if isinstance(text, str) else ""
    word_count = count_words(original)

    cleaned_basic = clean_basic_text(original)
    if not cleaned_basic:
        return PreprocessedDocument(
            original_text=original,
            cleaned_text="",
            tokens=[],
            word_count=0,
        )

    try:
        raw_tokens = [
            tok for tok in word_tokenize(cleaned_basic) if tok.isalnum()
        ]
    except LookupError:
        raw_tokens = _WORD_RE.findall(cleaned_basic)
    if not raw_tokens:
        return PreprocessedDocument(
            original_text=original,
            cleaned_text="",
            tokens=[],
            word_count=word_count,
        )

    tokens = raw_tokens
    if remove_stopwords:
        stop_set = _get_english_stopwords()
        filtered = [tok for tok in tokens if tok not in stop_set]
        # Keep original tokens only if every token in a tiny input was a stopword.
        if filtered:
            tokens = filtered

    if lemmatize:
        lemmatizer = _get_lemmatizer()
        try:
            tokens = [lemmatizer.lemmatize(tok) for tok in tokens]
        except LookupError:
            pass

    return PreprocessedDocument(
        original_text=original,
        cleaned_text=" ".join(tokens),
        tokens=tokens,
        word_count=word_count,
    )
