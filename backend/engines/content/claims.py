"""Factual claim extraction.

Implements the claim-extraction stage of the Content Intelligence
Engine: identifying candidate factual statements within analyzed
content, segmenting and normalizing them, scoring how likely each is
to be a verifiable factual claim, and packaging results into
standardized claim objects.
"""

import re
from dataclasses import dataclass, field
from enum import StrEnum
from typing import Any

from core.system import get_logger
from engines.content.analysis import extract_entities, get_zero_shot_classifier
from engines.content.preprocess import get_nlp_model, segment_sentences

logger = get_logger("trustlens.engine")

# Labels used to classify each candidate sentence's statement type.
STATEMENT_TYPE_LABELS: tuple[str, ...] = (
    "factual claim",
    "opinion",
    "question",
    "instruction",
)

# Minimum classifier confidence for a sentence to be treated as a claim.
DEFAULT_CLAIM_CONFIDENCE_THRESHOLD: float = 0.55

# Minimum word count for a sentence to be considered as a claim candidate.
MIN_CLAIM_WORD_COUNT: int = 4

_OPINION_MARKERS: tuple[str, ...] = (
    "i think",
    "i believe",
    "in my opinion",
    "i feel",
    "personally",
    "should",
    "might",
    "maybe",
    "probably",
)


# ----------------------------------------------------------------------
# Structured claim models
# ----------------------------------------------------------------------


class ClaimType(StrEnum):
    """Broad classification of a claim's statement type."""

    FACTUAL = "factual claim"
    OPINION = "opinion"
    QUESTION = "question"
    INSTRUCTION = "instruction"


@dataclass
class ExtractedClaimCandidate:
    """A standardized, structured representation of a candidate claim.

    Attributes:
        text: The normalized claim text.
        original_sentence: The original, unmodified sentence the claim
            was derived from.
        claim_type: The classified statement type.
        confidence: Classifier confidence that this sentence is a
            factual claim (0.0-1.0).
        entities: Named entities found within the claim text.
        topic: A best-guess topic label for the claim, derived from its
            entity/keyword content, if available.
        start_char: Character offset where the claim begins in the
            source text, if known.
        end_char: Character offset where the claim ends in the source
            text, if known.
        metadata: Additional structured metadata about the claim.
    """

    text: str
    original_sentence: str
    claim_type: ClaimType
    confidence: float
    entities: list[dict[str, Any]] = field(default_factory=list)
    topic: str | None = None
    start_char: int | None = None
    end_char: int | None = None
    metadata: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        """Convert this claim candidate into a plain dictionary.

        Returns:
            dict[str, Any]: A JSON-serializable representation of the
                claim candidate.
        """
        return {
            "text": self.text,
            "original_sentence": self.original_sentence,
            "claim_type": self.claim_type.value,
            "confidence": self.confidence,
            "entities": self.entities,
            "topic": self.topic,
            "start_char": self.start_char,
            "end_char": self.end_char,
            "metadata": self.metadata,
        }


# ----------------------------------------------------------------------
# Claim segmentation
# ----------------------------------------------------------------------


def segment_claim_candidates(text: str) -> list[str]:
    """Segment text into sentence-level claim candidates.

    Args:
        text: The input text to segment.

    Returns:
        list[str]: Sentences that pass basic structural filters (not a
            question, contains a verb, meets the minimum word count).
    """
    nlp = get_nlp_model()
    sentences = segment_sentences(text)

    candidates: list[str] = []
    for sentence in sentences:
        if _is_structurally_eligible(sentence, nlp):
            candidates.append(sentence)

    return candidates


def _is_structurally_eligible(sentence: str, nlp: Any) -> bool:
    """Check whether a sentence is structurally eligible to be a claim.

    Args:
        sentence: The candidate sentence.
        nlp: A loaded spaCy ``Language`` pipeline.

    Returns:
        bool: ``True`` if the sentence has enough words, is not a
            question, and contains at least one verb.
    """
    stripped = sentence.strip()

    if stripped.endswith("?"):
        return False

    words = stripped.split()
    if len(words) < MIN_CLAIM_WORD_COUNT:
        return False

    doc = nlp(stripped)
    has_verb = any(token.pos_ in {"VERB", "AUX"} for token in doc)

    return has_verb


# ----------------------------------------------------------------------
# Claim normalization
# ----------------------------------------------------------------------

_WHITESPACE_RE = re.compile(r"\s+")


def normalize_claim_text(sentence: str) -> str:
    """Normalize a candidate claim's text for consistent downstream
    processing.

    Args:
        sentence: The raw candidate sentence.

    Returns:
        str: The normalized claim text (collapsed whitespace, trimmed
            leading/trailing punctuation artifacts).
    """
    normalized = _WHITESPACE_RE.sub(" ", sentence).strip()
    normalized = normalized.strip("\"'“”‘’")
    return normalized


# ----------------------------------------------------------------------
# Claim identification & confidence scoring
# ----------------------------------------------------------------------


def _matches_opinion_marker(sentence: str) -> bool:
    """Check whether a sentence contains a common opinion-indicating
    phrase.

    Args:
        sentence: The candidate sentence.

    Returns:
        bool: ``True`` if an opinion marker phrase is present.
    """
    lowered = sentence.lower()
    return any(marker in lowered for marker in _OPINION_MARKERS)


def classify_statement_type(sentence: str) -> dict[str, Any]:
    """Classify a sentence's statement type using zero-shot
    classification.

    Args:
        sentence: The candidate sentence to classify.

    Returns:
        dict[str, Any]: A dictionary with ``"claim_type"`` (best-matching
            ``ClaimType``) and ``"confidence"`` (classifier score for
            the ``"factual claim"`` label, rounded to 4 decimal places).
    """
    classifier = get_zero_shot_classifier()
    result = classifier(
        sentence, candidate_labels=list(STATEMENT_TYPE_LABELS), multi_label=False
    )

    label_scores = dict(zip(result["labels"], result["scores"]))
    top_label = result["labels"][0]

    factual_confidence = float(label_scores.get(ClaimType.FACTUAL.value, 0.0))

    try:
        claim_type = ClaimType(top_label)
    except ValueError:
        claim_type = ClaimType.FACTUAL

    return {
        "claim_type": claim_type,
        "confidence": round(factual_confidence, 4),
    }


def identify_claim(
    sentence: str, confidence_threshold: float = DEFAULT_CLAIM_CONFIDENCE_THRESHOLD
) -> ExtractedClaimCandidate | None:
    """Identify whether a single sentence constitutes a verifiable
    factual claim.

    Args:
        sentence: The candidate sentence to evaluate.
        confidence_threshold: Minimum factual-claim confidence required
            to accept the sentence as a claim. Defaults to
            ``DEFAULT_CLAIM_CONFIDENCE_THRESHOLD``.

    Returns:
        ExtractedClaimCandidate | None: A structured claim candidate if
            the sentence is accepted as a factual claim, otherwise
            ``None``.
    """
    normalized = normalize_claim_text(sentence)

    if not normalized:
        return None

    classification = classify_statement_type(normalized)
    claim_type: ClaimType = classification["claim_type"]
    confidence: float = classification["confidence"]

    if _matches_opinion_marker(normalized):
        confidence = min(confidence, 0.4)
        if claim_type == ClaimType.FACTUAL:
            claim_type = ClaimType.OPINION

    if claim_type != ClaimType.FACTUAL or confidence < confidence_threshold:
        return None

    entities = extract_entities(normalized)

    return ExtractedClaimCandidate(
        text=normalized,
        original_sentence=sentence,
        claim_type=claim_type,
        confidence=confidence,
        entities=entities,
        topic=entities[0]["label"] if entities else None,
        metadata={
            "word_count": len(normalized.split()),
            "entity_count": len(entities),
        },
    )


# ----------------------------------------------------------------------
# Full claim extraction pipeline
# ----------------------------------------------------------------------


def extract_claims(
    text: str, confidence_threshold: float = DEFAULT_CLAIM_CONFIDENCE_THRESHOLD
) -> list[ExtractedClaimCandidate]:
    """Extract all verifiable factual claims from a piece of text.

    Runs claim segmentation followed by per-sentence identification and
    confidence scoring, returning only sentences accepted as factual
    claims.

    Args:
        text: The input text to extract claims from.
        confidence_threshold: Minimum factual-claim confidence required
            to accept a sentence as a claim. Defaults to
            ``DEFAULT_CLAIM_CONFIDENCE_THRESHOLD``.

    Returns:
        list[ExtractedClaimCandidate]: The list of accepted claim
            candidates, in their original order of appearance.
    """
    candidates = segment_claim_candidates(text)

    claims: list[ExtractedClaimCandidate] = []
    for sentence in candidates:
        claim = identify_claim(sentence, confidence_threshold=confidence_threshold)
        if claim is not None:
            claims.append(claim)

    logger.info(
        "Extracted claims | candidates=%s | accepted=%s", len(candidates), len(claims)
    )

    return claims


def extract_claims_as_dicts(
    text: str, confidence_threshold: float = DEFAULT_CLAIM_CONFIDENCE_THRESHOLD
) -> list[dict[str, Any]]:
    """Extract factual claims from text and return them as plain
    dictionaries.

    Convenience wrapper around ``extract_claims`` for callers that need
    JSON-serializable output directly.

    Args:
        text: The input text to extract claims from.
        confidence_threshold: Minimum factual-claim confidence required
            to accept a sentence as a claim. Defaults to
            ``DEFAULT_CLAIM_CONFIDENCE_THRESHOLD``.

    Returns:
        list[dict[str, Any]]: The list of accepted claims, serialized
            as dictionaries.
    """
    return [claim.to_dict() for claim in extract_claims(text, confidence_threshold)]