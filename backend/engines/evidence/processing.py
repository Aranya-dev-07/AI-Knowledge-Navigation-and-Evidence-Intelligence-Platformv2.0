"""Evidence processing and ranking.

Transforms raw, retrieved evidence items into ranked, classified
research results: filtering low-quality items, scoring credibility and
relevance, classifying each item's stance relative to a claim
(supporting/contradicting/neutral), and computing an overall confidence
score. Built on Sentence Transformers for semantic similarity and
scikit-learn for score normalization.
"""

import math
from dataclasses import dataclass, field
from enum import StrEnum
from typing import Any

import numpy as np
from sklearn.preprocessing import MinMaxScaler

from core.system import get_logger
from engines.content.analysis import get_embedding_model, get_zero_shot_classifier
from engines.evidence.retrieval import EvidenceSourceType, RawEvidenceItem

logger = get_logger("trustlens.engine")

# Baseline credibility weights per source type, reflecting general
# editorial/peer-review rigor. Combined with citation-based scoring.
_SOURCE_CREDIBILITY_BASE: dict[EvidenceSourceType, float] = {
    EvidenceSourceType.CROSSREF: 0.85,
    EvidenceSourceType.SEMANTIC_SCHOLAR: 0.85,
    EvidenceSourceType.ARXIV: 0.65,
    EvidenceSourceType.WIKIPEDIA: 0.55,
}

STANCE_LABELS: tuple[str, ...] = (
    "supports the claim",
    "contradicts the claim",
    "unrelated to the claim",
)

DEFAULT_MIN_RELEVANCE: float = 0.25
DEFAULT_MIN_SUMMARY_LENGTH: int = 20


# ----------------------------------------------------------------------
# Standardized evidence objects
# ----------------------------------------------------------------------


class EvidenceStance(StrEnum):
    """Stance of a piece of evidence relative to the claim it was
    retrieved for.
    """

    SUPPORTING = "supporting"
    CONTRADICTING = "contradicting"
    NEUTRAL = "neutral"


@dataclass
class ProcessedEvidence:
    """A fully processed, ranked evidence item, ready for use by the
    verification engine.

    Attributes:
        title: The title of the source document/article.
        summary: An abstract, excerpt, or summary of the source.
        url: A canonical URL for the source, if available.
        doi: The source's DOI, if available.
        source_type: Which repository/provider this item came from.
        stance: The item's classified stance relative to the claim.
        credibility_score: Trustworthiness score for the source
            (0.0-1.0), based on source type and citation signals.
        relevance_score: Semantic similarity between the claim and the
            evidence content (0.0-1.0).
        confidence: Overall confidence in this item's usefulness as
            evidence, combining credibility and relevance (0.0-1.0).
        metadata: Additional structured metadata about the evidence
            item.
    """

    title: str
    summary: str
    url: str | None
    doi: str | None
    source_type: EvidenceSourceType
    stance: EvidenceStance
    credibility_score: float
    relevance_score: float
    confidence: float
    metadata: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        """Convert this processed evidence item into a plain
        dictionary.

        Returns:
            dict[str, Any]: A JSON-serializable representation of the
                processed evidence item.
        """
        return {
            "title": self.title,
            "summary": self.summary,
            "url": self.url,
            "doi": self.doi,
            "source_type": self.source_type.value,
            "stance": self.stance.value,
            "credibility_score": self.credibility_score,
            "relevance_score": self.relevance_score,
            "confidence": self.confidence,
            "metadata": self.metadata,
        }


# ----------------------------------------------------------------------
# Evidence filtering
# ----------------------------------------------------------------------


def filter_evidence(
    items: list[RawEvidenceItem],
    min_summary_length: int = DEFAULT_MIN_SUMMARY_LENGTH,
) -> list[RawEvidenceItem]:
    """Filter out low-quality evidence items before scoring.

    Removes items with missing titles or summaries that are too short
    to provide meaningful evidentiary content.

    Args:
        items: The raw evidence items to filter.
        min_summary_length: Minimum character length required for an
            item's summary to be retained. Defaults to
            ``DEFAULT_MIN_SUMMARY_LENGTH``.

    Returns:
        list[RawEvidenceItem]: The filtered evidence items.
    """
    filtered = [
        item
        for item in items
        if item.title.strip()
        and item.title.strip().lower() != "untitled"
        and len(item.summary.strip()) >= min_summary_length
    ]

    logger.info("Filtered evidence | before=%s | after=%s", len(items), len(filtered))
    return filtered


# ----------------------------------------------------------------------
# Credibility scoring
# ----------------------------------------------------------------------


def _citation_score(citation_count: int | None) -> float:
    """Compute a normalized citation-based credibility signal.

    Args:
        citation_count: The raw citation count reported by the source,
            if available.

    Returns:
        float: A logarithmically scaled score in the range 0.0-0.15,
            used as a bonus on top of the source's base credibility.
    """
    if not citation_count or citation_count <= 0:
        return 0.0
    return min(0.15, math.log10(citation_count + 1) / 20)


def score_credibility(item: RawEvidenceItem) -> float:
    """Score the credibility of an evidence item.

    Combines a source-type baseline (reflecting editorial/peer-review
    rigor) with a citation-count bonus.

    Args:
        item: The evidence item to score.

    Returns:
        float: A credibility score in the range 0.0-1.0, rounded to 4
            decimal places.
    """
    base = _SOURCE_CREDIBILITY_BASE.get(item.source_type, 0.5)
    bonus = _citation_score(item.citation_count)
    return round(min(1.0, base + bonus), 4)


# ----------------------------------------------------------------------
# Relevance ranking
# ----------------------------------------------------------------------


def score_relevance(claim_text: str, items: list[RawEvidenceItem]) -> list[float]:
    """Score the semantic relevance of each evidence item to a claim.

    Args:
        claim_text: The factual claim being investigated.
        items: The evidence items to score.

    Returns:
        list[float]: Cosine similarity scores between the claim and
            each item's title+summary, in the range 0.0-1.0, in the
            same order as ``items``.
    """
    if not items:
        return []

    model = get_embedding_model()

    claim_embedding = model.encode(claim_text, convert_to_numpy=True)
    item_texts = [f"{item.title}. {item.summary}" for item in items]
    item_embeddings = model.encode(item_texts, convert_to_numpy=True)

    claim_norm = claim_embedding / (np.linalg.norm(claim_embedding) + 1e-10)
    item_norms = item_embeddings / (
        np.linalg.norm(item_embeddings, axis=1, keepdims=True) + 1e-10
    )

    similarities = item_norms @ claim_norm

    # Cosine similarity ranges [-1, 1]; rescale to [0, 1] for consistent
    # downstream confidence calculations.
    rescaled = (similarities + 1.0) / 2.0

    return [round(float(score), 4) for score in rescaled]


def rank_by_relevance(
    items: list[ProcessedEvidence], descending: bool = True
) -> list[ProcessedEvidence]:
    """Rank processed evidence items by relevance score.

    Args:
        items: The processed evidence items to rank.
        descending: If ``True``, sort from most to least relevant.
            Defaults to ``True``.

    Returns:
        list[ProcessedEvidence]: The items sorted by relevance score.
    """
    return sorted(items, key=lambda item: item.relevance_score, reverse=descending)


# ----------------------------------------------------------------------
# Evidence classification (supporting vs contradicting)
# ----------------------------------------------------------------------


def classify_stance(claim_text: str, item: RawEvidenceItem) -> tuple[EvidenceStance, float]:
    """Classify an evidence item's stance relative to a claim.

    Uses zero-shot classification to determine whether the evidence
    supports, contradicts, or is unrelated to the claim.

    Args:
        claim_text: The factual claim being investigated.
        item: The evidence item to classify.

    Returns:
        tuple[EvidenceStance, float]: The classified stance and the
            classifier's confidence for that stance (rounded to 4
            decimal places).
    """
    excerpt = f"{item.title}. {item.summary}"[:1000]

    if not excerpt.strip():
        return EvidenceStance.NEUTRAL, 0.0

    classifier = get_zero_shot_classifier()
    hypothesis_template = f"Regarding the claim '{claim_text}', this evidence {{}}."

    result = classifier(
        excerpt,
        candidate_labels=list(STANCE_LABELS),
        hypothesis_template=hypothesis_template,
        multi_label=False,
    )

    top_label = result["labels"][0]
    top_score = round(float(result["scores"][0]), 4)

    stance_map = {
        "supports the claim": EvidenceStance.SUPPORTING,
        "contradicts the claim": EvidenceStance.CONTRADICTING,
        "unrelated to the claim": EvidenceStance.NEUTRAL,
    }

    return stance_map.get(top_label, EvidenceStance.NEUTRAL), top_score


# ----------------------------------------------------------------------
# Confidence calculation
# ----------------------------------------------------------------------


def calculate_confidence(
    credibility_score: float,
    relevance_score: float,
    stance_confidence: float,
    credibility_weight: float = 0.35,
    relevance_weight: float = 0.35,
    stance_weight: float = 0.30,
) -> float:
    """Calculate an overall confidence score for a processed evidence
    item.

    Combines credibility, relevance, and stance-classification
    confidence into a single weighted score.

    Args:
        credibility_score: The item's credibility score (0.0-1.0).
        relevance_score: The item's relevance score (0.0-1.0).
        stance_confidence: The classifier's confidence in the item's
            stance (0.0-1.0).
        credibility_weight: Weight applied to credibility. Defaults to
            0.35.
        relevance_weight: Weight applied to relevance. Defaults to
            0.35.
        stance_weight: Weight applied to stance confidence. Defaults to
            0.30.

    Returns:
        float: The combined confidence score, in the range 0.0-1.0,
            rounded to 4 decimal places.
    """
    total_weight = credibility_weight + relevance_weight + stance_weight
    weighted_sum = (
        credibility_score * credibility_weight
        + relevance_score * relevance_weight
        + stance_confidence * stance_weight
    )
    return round(weighted_sum / total_weight, 4)


def normalize_scores(scores: list[float]) -> list[float]:
    """Normalize a batch of scores into the 0.0-1.0 range using
    min-max scaling.

    Useful for rescaling raw scores (e.g. citation counts) consistently
    across a batch before combining them with other signals.

    Args:
        scores: The raw scores to normalize.

    Returns:
        list[float]: The min-max normalized scores, rounded to 4
            decimal places. Returns a list of 1.0s if all input scores
            are identical.
    """
    if not scores:
        return []

    array = np.array(scores, dtype=float).reshape(-1, 1)

    if np.allclose(array, array[0]):
        return [1.0 for _ in scores]

    scaler = MinMaxScaler()
    normalized = scaler.fit_transform(array).flatten()

    return [round(float(value), 4) for value in normalized]


# ----------------------------------------------------------------------
# Evidence metadata generation
# ----------------------------------------------------------------------


def generate_evidence_metadata(
    item: RawEvidenceItem, credibility_score: float, relevance_score: float
) -> dict[str, Any]:
    """Generate structured metadata for a processed evidence item.

    Args:
        item: The raw evidence item.
        credibility_score: The item's computed credibility score.
        relevance_score: The item's computed relevance score.

    Returns:
        dict[str, Any]: Metadata including authorship info, citation
            count, publication date, and derived quality flags.
    """
    return {
        "authors": item.authors,
        "author_count": len(item.authors),
        "citation_count": item.citation_count,
        "published_at": item.published_at,
        "has_doi": item.doi is not None,
        "is_high_credibility": credibility_score >= 0.75,
        "is_highly_relevant": relevance_score >= 0.7,
    }


# ----------------------------------------------------------------------
# Full processing pipeline
# ----------------------------------------------------------------------


def process_evidence(
    claim_text: str,
    items: list[RawEvidenceItem],
    min_relevance: float = DEFAULT_MIN_RELEVANCE,
) -> list[ProcessedEvidence]:
    """Run the full evidence processing pipeline for a claim.

    Filters low-quality items, then scores credibility, relevance, and
    stance for each remaining item, discards items below the minimum
    relevance threshold, and returns the results ranked by relevance.

    Args:
        claim_text: The factual claim being investigated.
        items: The raw evidence items retrieved for the claim.
        min_relevance: Minimum relevance score required for an item to
            be retained. Defaults to ``DEFAULT_MIN_RELEVANCE``.

    Returns:
        list[ProcessedEvidence]: The processed, ranked evidence items.
    """
    filtered_items = filter_evidence(items)

    if not filtered_items:
        return []

    relevance_scores = score_relevance(claim_text, filtered_items)

    processed: list[ProcessedEvidence] = []
    for item, relevance_score in zip(filtered_items, relevance_scores):
        if relevance_score < min_relevance:
            continue

        credibility_score = score_credibility(item)
        stance, stance_confidence = classify_stance(claim_text, item)
        confidence = calculate_confidence(credibility_score, relevance_score, stance_confidence)
        metadata = generate_evidence_metadata(item, credibility_score, relevance_score)

        processed.append(
            ProcessedEvidence(
                title=item.title,
                summary=item.summary,
                url=item.url,
                doi=item.doi,
                source_type=item.source_type,
                stance=stance,
                credibility_score=credibility_score,
                relevance_score=relevance_score,
                confidence=confidence,
                metadata=metadata,
            )
        )

    ranked = rank_by_relevance(processed)

    logger.info(
        "Processed evidence | claim=%.60s | input=%s | output=%s",
        claim_text,
        len(items),
        len(ranked),
    )

    return ranked


def split_by_stance(
    items: list[ProcessedEvidence],
) -> dict[str, list[ProcessedEvidence]]:
    """Split processed evidence into supporting, contradicting, and
    neutral groups.

    Args:
        items: The processed evidence items to group.

    Returns:
        dict[str, list[ProcessedEvidence]]: A dictionary with keys
            ``"supporting"``, ``"contradicting"``, and ``"neutral"``,
            each containing the matching evidence items.
    """
    grouped: dict[str, list[ProcessedEvidence]] = {
        EvidenceStance.SUPPORTING.value: [],
        EvidenceStance.CONTRADICTING.value: [],
        EvidenceStance.NEUTRAL.value: [],
    }

    for item in items:
        grouped[item.stance.value].append(item)

    return grouped