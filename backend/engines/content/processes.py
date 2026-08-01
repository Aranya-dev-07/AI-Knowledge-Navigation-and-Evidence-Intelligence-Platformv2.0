"""Text preprocessing utilities.

Implements reusable functions for cleaning, normalizing, and analyzing
raw text extracted by the content loaders: language detection,
whitespace/character normalization, sentence segmentation, tokenization,
stop-word removal, metadata enrichment, and basic document statistics.
"""

import re
import unicodedata
from functools import lru_cache
from typing import Any

import spacy
from langdetect import DetectorFactory, LangDetectException, detect_langs
from spacy.language import Language

from core.config import settings
from core.system import get_logger

logger = get_logger("trustlens.engine")

# Ensure deterministic language detection results across runs.
DetectorFactory.seed = 0


# ----------------------------------------------------------------------
# spaCy model loading
# ----------------------------------------------------------------------


@lru_cache(maxsize=1)
def get_nlp_model() -> Language:
    """Load (and cache) the configured spaCy language model.

    Returns:
        Language: The loaded spaCy ``Language`` pipeline.

    Raises:
        OSError: If the configured spaCy model is not installed.
    """
    return spacy.load(settings.SPACY_MODEL_NAME)


# ----------------------------------------------------------------------
# Text cleaning
# ----------------------------------------------------------------------

_WHITESPACE_RE = re.compile(r"[ \t\f\v]+")
_MULTI_NEWLINE_RE = re.compile(r"\n{3,}")
_CONTROL_CHARS_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")
_URL_RE = re.compile(r"https?://\S+")
_EMAIL_RE = re.compile(r"\b[\w.+-]+@[\w-]+\.[\w.-]+\b")


def clean_text(
    text: str,
    strip_urls: bool = False,
    strip_emails: bool = False,
) -> str:
    """Clean raw text by removing control characters and normalizing
    whitespace.

    Args:
        text: The raw input text.
        strip_urls: If ``True``, remove URLs from the text. Defaults to
            ``False``.
        strip_emails: If ``True``, remove email addresses from the
            text. Defaults to ``False``.

    Returns:
        str: The cleaned text.
    """
    cleaned = _CONTROL_CHARS_RE.sub("", text)

    if strip_urls:
        cleaned = _URL_RE.sub(" ", cleaned)
    if strip_emails:
        cleaned = _EMAIL_RE.sub(" ", cleaned)

    cleaned = _WHITESPACE_RE.sub(" ", cleaned)
    cleaned = _MULTI_NEWLINE_RE.sub("\n\n", cleaned)
    cleaned = "\n".join(line.strip() for line in cleaned.split("\n"))

    return cleaned.strip()


# ----------------------------------------------------------------------
# Normalization
# ----------------------------------------------------------------------


def normalize_text(text: str, lowercase: bool = False) -> str:
    """Normalize text using Unicode NFKC normalization and optional
    case folding.

    Args:
        text: The input text to normalize.
        lowercase: If ``True``, lower-case the normalized text. Defaults
            to ``False``.

    Returns:
        str: The normalized text.
    """
    normalized = unicodedata.normalize("NFKC", text)
    return normalized.lower() if lowercase else normalized


def normalize_quotes_and_dashes(text: str) -> str:
    """Normalize typographic quotes and dashes to their ASCII
    equivalents.

    Args:
        text: The input text to normalize.

    Returns:
        str: Text with smart quotes and en/em dashes replaced by plain
            ASCII equivalents.
    """
    replacements = {
        "\u2018": "'",
        "\u2019": "'",
        "\u201c": '"',
        "\u201d": '"',
        "\u2013": "-",
        "\u2014": "-",
        "\u2026": "...",
    }
    for original, replacement in replacements.items():
        text = text.replace(original, replacement)
    return text


# ----------------------------------------------------------------------
# Language detection
# ----------------------------------------------------------------------


def detect_language(text: str) -> dict[str, Any]:
    """Detect the most probable language of a piece of text.

    Args:
        text: The text to analyze. Should contain enough content for a
            reliable detection (a few words at minimum).

    Returns:
        dict[str, Any]: A dictionary with ``"language"`` (ISO 639-1
            code, or ``None`` if detection failed) and ``"confidence"``
            (probability of the top candidate, 0.0 if detection failed).
    """
    sample = text.strip()

    if not sample:
        return {"language": None, "confidence": 0.0}

    try:
        candidates = detect_langs(sample)
    except LangDetectException:
        logger.warning("Language detection failed for provided text sample")
        return {"language": None, "confidence": 0.0}

    if not candidates:
        return {"language": None, "confidence": 0.0}

    top = candidates[0]
    return {"language": top.lang, "confidence": round(float(top.prob), 4)}


# ----------------------------------------------------------------------
# Sentence segmentation
# ----------------------------------------------------------------------


def segment_sentences(text: str) -> list[str]:
    """Segment text into individual sentences using spaCy.

    Args:
        text: The input text to segment.

    Returns:
        list[str]: A list of non-empty, whitespace-trimmed sentences,
            in their original order.
    """
    nlp = get_nlp_model()
    doc = nlp(text)
    return [sent.text.strip() for sent in doc.sents if sent.text.strip()]


# ----------------------------------------------------------------------
# Tokenization
# ----------------------------------------------------------------------


def tokenize(text: str, alpha_only: bool = False) -> list[str]:
    """Tokenize text into individual word tokens using spaCy.

    Args:
        text: The input text to tokenize.
        alpha_only: If ``True``, only include alphabetic tokens.
            Defaults to ``False``.

    Returns:
        list[str]: A list of token strings, in their original order.
    """
    nlp = get_nlp_model()
    doc = nlp(text)

    if alpha_only:
        return [token.text for token in doc if token.is_alpha]
    return [token.text for token in doc if not token.is_space]


def lemmatize(text: str) -> list[str]:
    """Lemmatize the tokens in a piece of text using spaCy.

    Args:
        text: The input text to lemmatize.

    Returns:
        list[str]: A list of lemma strings for each alphabetic token.
    """
    nlp = get_nlp_model()
    doc = nlp(text)
    return [token.lemma_ for token in doc if token.is_alpha]


# ----------------------------------------------------------------------
# Stop-word removal
# ----------------------------------------------------------------------


def remove_stopwords(text: str) -> list[str]:
    """Remove stop words and punctuation from text, returning the
    remaining significant tokens.

    Args:
        text: The input text to filter.

    Returns:
        list[str]: The remaining token strings with stop words,
            punctuation, and whitespace tokens removed.
    """
    nlp = get_nlp_model()
    doc = nlp(text)
    return [
        token.text
        for token in doc
        if not token.is_stop and not token.is_punct and not token.is_space
    ]


def filter_stopwords_from_tokens(tokens: list[str]) -> list[str]:
    """Filter stop words out of an already-tokenized list of strings.

    Args:
        tokens: A list of pre-tokenized strings.

    Returns:
        list[str]: The tokens with any stop words removed.
    """
    nlp = get_nlp_model()
    stopwords = nlp.Defaults.stop_words
    return [token for token in tokens if token.lower() not in stopwords]


# ----------------------------------------------------------------------
# Document statistics
# ----------------------------------------------------------------------


def compute_document_statistics(text: str) -> dict[str, Any]:
    """Compute basic descriptive statistics for a document.

    Args:
        text: The input text to analyze.

    Returns:
        dict[str, Any]: Statistics including character count, word
            count, sentence count, average word length, average
            sentence length (in words), and estimated reading time (in
            minutes, at 200 words per minute).
    """
    sentences = segment_sentences(text)
    words = tokenize(text, alpha_only=True)

    char_count = len(text)
    word_count = len(words)
    sentence_count = len(sentences)

    avg_word_length = (
        sum(len(word) for word in words) / word_count if word_count else 0.0
    )
    avg_sentence_length = (
        word_count / sentence_count if sentence_count else 0.0
    )
    estimated_reading_time_minutes = word_count / 200 if word_count else 0.0

    return {
        "character_count": char_count,
        "word_count": word_count,
        "sentence_count": sentence_count,
        "average_word_length": round(avg_word_length, 2),
        "average_sentence_length": round(avg_sentence_length, 2),
        "estimated_reading_time_minutes": round(estimated_reading_time_minutes, 2),
    }


# ----------------------------------------------------------------------
# Metadata enrichment
# ----------------------------------------------------------------------


def enrich_metadata(text: str, existing_metadata: dict[str, Any] | None = None) -> dict[str, Any]:
    """Enrich existing content metadata with language detection and
    document statistics derived from the text.

    Args:
        text: The text content to analyze.
        existing_metadata: Metadata already associated with the content
            (e.g. from a loader). Defaults to an empty dictionary.

    Returns:
        dict[str, Any]: A new dictionary combining the existing
            metadata with detected language info and document
            statistics.
    """
    enriched: dict[str, Any] = dict(existing_metadata or {})

    language_info = detect_language(text)
    enriched["language"] = language_info["language"]
    enriched["language_confidence"] = language_info["confidence"]

    enriched["statistics"] = compute_document_statistics(text)

    return enriched


# ----------------------------------------------------------------------
# Combined preprocessing pipeline
# ----------------------------------------------------------------------


def preprocess_text(
    text: str,
    strip_urls: bool = False,
    strip_emails: bool = False,
    lowercase: bool = False,
) -> dict[str, Any]:
    """Run the full text preprocessing pipeline on a piece of text.

    Combines cleaning, normalization, language detection, sentence
    segmentation, tokenization, stop-word removal, and document
    statistics into a single result.

    Args:
        text: The raw input text to preprocess.
        strip_urls: If ``True``, remove URLs during cleaning. Defaults
            to ``False``.
        strip_emails: If ``True``, remove email addresses during
            cleaning. Defaults to ``False``.
        lowercase: If ``True``, lower-case the text during
            normalization. Defaults to ``False``.

    Returns:
        dict[str, Any]: A dictionary containing the ``"cleaned_text"``,
            ``"sentences"``, ``"tokens"``, ``"significant_tokens"``
            (stop words removed), ``"language"``, and ``"statistics"``.
    """
    cleaned = clean_text(text, strip_urls=strip_urls, strip_emails=strip_emails)
    cleaned = normalize_quotes_and_dashes(cleaned)
    normalized = normalize_text(cleaned, lowercase=lowercase)

    language_info = detect_language(normalized)
    sentences = segment_sentences(normalized)
    tokens = tokenize(normalized, alpha_only=True)
    significant_tokens = remove_stopwords(normalized)
    statistics = compute_document_statistics(normalized)

    return {
        "cleaned_text": normalized,
        "sentences": sentences,
        "tokens": tokens,
        "significant_tokens": significant_tokens,
        "language": language_info,
        "statistics": statistics,
    }