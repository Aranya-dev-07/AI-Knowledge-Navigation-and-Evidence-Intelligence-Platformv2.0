"""Evidence validation and verification.

Implements the validation layer of the Verification & Explainable
Intelligence Engine: evidence quality assessment, source credibility
evaluation, relevance scoring, duplicate detection, low-quality
filtering, cross-source consistency analysis, contradiction detection,
consensus measurement, and aggregate verification metrics. Consumes
the structured evidence packages produced by the Evidence Intelligence
Engine and returns standardized verification results.
"""

import asyncio
import re
from dataclasses import dataclass, field
from enum import StrEnum
from typing import Any

import numpy as np

from core.system import EngineProcessingError, get_logger
from engines.content.analysis import get_embedding_model
from engines.evidence.pipeline import EvidencePackage
from engines.evidence.processing import EvidenceStance, ProcessedEvidence

logger = get_logger("trustlens.engine")

DEFAULT_MIN_QUALITY_SCORE: float = 0.4
HIGH_AGREEMENT_THRESHOLD: float = 0.75
CONTRADICTION_SIMILARITY_THRESHOLD: float = 0.55


class VerifierError(EngineProcessingError):
    """Raised when evidence validation/verification fails."""


# ----------------------------------------------------------------------
# Standardized verification result objects
# ----------------------------------------------------------------------


class ConsensusLevel(StrEnum):
    """Qualitative level of agreement across evidence sources."""

    STRONG_CONSENSUS = "strong_consensus"
    MODERATE_CONSENSUS = "moderate_consensus"
    MIXED = "mixed"
    CONFLICTING = "conflicting"
    INSUFFICIENT_EVIDENCE = "insufficient_evidence"


@dataclass
class EvidenceQualityAssessment:
    """Quality assessment for a single evidence item.

    Attributes:
        title: The evidence item's title, for traceability.
        quality_score: Combined quality score (0.0-1.0).
        credibility_score: The item's source credibility score.
        relevance_score: The item's semantic relevance score.
        completeness_score: Score reflecting metadata completeness
            (authors, date, link).
        is_acceptable: Whether the item meets the minimum quality bar.
    """

    title: str
    quality_score: float
    credibility_score: float
    relevance_score: float
    completeness_score: float
    is_acceptable: bool


@dataclass
class ContradictionRecord:
    """A detected contradiction between two evidence items.

    Attributes:
        item_a_title: Title of the first (typically supporting) item.
        item_b_title: Title of the second (typically contradicting)
            item.
        semantic_similarity: Semantic similarity between the two
            items' content (high similarity + opposing stance implies
            direct contradiction).
    """

    item_a_title: str
    item_b_title: str
    semantic_similarity: float


@dataclass
class ConsistencyAnalysisResult:
    """Result of cross-source consistency analysis.

    Attributes:
        agreement_score: Average pairwise semantic agreement among
            same-stance evidence items (0.0-1.0).
        consensus_level: Qualitative consensus classification.
        contradictions: Detected contradiction records between
            supporting and contradicting evidence.
        supporting_count: Number of supporting evidence items.
        contradicting_count: Number of contradicting evidence items.
        neutral_count: Number of neutral evidence items.
    """

    agreement_score: float
    consensus_level: ConsensusLevel
    contradictions: list[ContradictionRecord]
    supporting_count: int
    contradicting_count: int
    neutral_count: int


@dataclass
class VerificationMetrics:
    """Aggregate quantitative metrics describing an evidence package.

    Attributes:
        total_evidence_count: Total number of evidence items evaluated.
        average_credibility: Mean credibility score across all items.
        average_relevance: Mean relevance score across all items.
        average_quality: Mean quality score across all items.
        high_credibility_ratio: Fraction of items considered highly
            credible (credibility >= 0.75).
        source_diversity: Number of distinct source types represented.
    """

    total_evidence_count: int
    average_credibility: float
    average_relevance: float
    average_quality: float
    high_credibility_ratio: float
    source_diversity: int


@dataclass
class VerificationResult:
    """The standardized output of the evidence validation/verification
    process.

    Attributes:
        claim_text: The claim the evidence package was built for.
        accepted_evidence: Evidence items that passed quality
            filtering.
        rejected_evidence: Evidence items filtered out for low quality
            or duplication.
        quality_assessments: Per-item quality assessments for accepted
            evidence.
        consistency: The cross-source consistency analysis result.
        metrics: Aggregate verification metrics.
    """

    claim_text: str
    accepted_evidence: list[ProcessedEvidence]
    rejected_evidence: list[ProcessedEvidence]
    quality_assessments: list[EvidenceQualityAssessment]
    consistency: ConsistencyAnalysisResult
    metrics: VerificationMetrics

    def to_dict(self) -> dict[str, Any]:
        """Convert this verification result into a plain,
        JSON-serializable dictionary.

        Returns:
            dict[str, Any]: A dictionary representation of the
                verification result.
        """
        return {
            "claim_text": self.claim_text,
            "accepted_evidence": [item.to_dict() for item in self.accepted_evidence],
            "rejected_evidence": [item.to_dict() for item in self.rejected_evidence],
            "quality_assessments": [
                {
                    "title": qa.title,
                    "quality_score": qa.quality_score,
                    "credibility_score": qa.credibility_score,
                    "relevance_score": qa.relevance_score,
                    "completeness_score": qa.completeness_score,
                    "is_acceptable": qa.is_acceptable,
                }
                for qa in self.quality_assessments
            ],
            "consistency": {
                "agreement_score": self.consistency.agreement_score,
                "consensus_level": self.consistency.consensus_level.value,
                "contradictions": [
                    {
                        "item_a_title": c.item_a_title,
                        "item_b_title": c.item_b_title,
                        "semantic_similarity": c.semantic_similarity,
                    }
                    for c in self.consistency.contradictions
                ],
                "supporting_count": self.consistency.supporting_count,
                "contradicting_count": self.consistency.contradicting_count,
                "neutral_count": self.consistency.neutral_count,
            },
            "metrics": {
                "total_evidence_count": self.metrics.total_evidence_count,
                "average_credibility": self.metrics.average_credibility,
                "average_relevance": self.metrics.average_relevance,
                "average_quality": self.metrics.average_quality,
                "high_credibility_ratio": self.metrics.high_credibility_ratio,
                "source_diversity": self.metrics.source_diversity,
            },
        }


# ----------------------------------------------------------------------
# Evidence quality assessment
# ----------------------------------------------------------------------


def _completeness_score(item: ProcessedEvidence) -> float:
    """Score how complete an evidence item's metadata is.

    Args:
        item: The evidence item to assess.

    Returns:
        float: A completeness score in the range 0.0-1.0, based on the
            presence of authors, a publication date, and a resolvable
            link (URL or DOI).
    """
    signals = [
        bool(item.metadata.get("authors")),
        bool(item.metadata.get("published_at")),
        bool(item.url or item.doi),
    ]
    return round(sum(signals) / len(signals), 4)


def assess_evidence_quality(item: ProcessedEvidence) -> EvidenceQualityAssessment:
    """Assess the overall quality of a single evidence item.

    Combines credibility, relevance, and metadata completeness into a
    single quality score.

    Args:
        item: The processed evidence item to assess.

    Returns:
        EvidenceQualityAssessment: The item's quality assessment.
    """
    completeness = _completeness_score(item)
    quality_score = round(
        (item.credibility_score * 0.45) + (item.relevance_score * 0.4) + (completeness * 0.15),
        4,
    )

    return EvidenceQualityAssessment(
        title=item.title,
        quality_score=quality_score,
        credibility_score=item.credibility_score,
        relevance_score=item.relevance_score,
        completeness_score=completeness,
        is_acceptable=quality_score >= DEFAULT_MIN_QUALITY_SCORE,
    )


def assess_evidence_quality_batch(
    items: list[ProcessedEvidence],
) -> list[EvidenceQualityAssessment]:
    """Assess the quality of a batch of evidence items.

    Args:
        items: The processed evidence items to assess.

    Returns:
        list[EvidenceQualityAssessment]: The quality assessment for
            each item, in the same order.
    """
    return [assess_evidence_quality(item) for item in items]


# ----------------------------------------------------------------------
# Source credibility evaluation
# ----------------------------------------------------------------------


def evaluate_source_credibility(items: list[ProcessedEvidence]) -> dict[str, Any]:
    """Evaluate aggregate source credibility across an evidence set.

    Args:
        items: The processed evidence items to evaluate.

    Returns:
        dict[str, Any]: A dictionary with ``"average_credibility"``,
            ``"high_credibility_ratio"`` (fraction scoring >= 0.75),
            and ``"credibility_by_source_type"`` (mean credibility per
            source type).
    """
    if not items:
        return {
            "average_credibility": 0.0,
            "high_credibility_ratio": 0.0,
            "credibility_by_source_type": {},
        }

    scores = [item.credibility_score for item in items]
    high_count = sum(1 for score in scores if score >= 0.75)

    by_source: dict[str, list[float]] = {}
    for item in items:
        by_source.setdefault(item.source_type.value, []).append(item.credibility_score)

    credibility_by_source_type = {
        source: round(sum(values) / len(values), 4) for source, values in by_source.items()
    }

    return {
        "average_credibility": round(sum(scores) / len(scores), 4),
        "high_credibility_ratio": round(high_count / len(items), 4),
        "credibility_by_source_type": credibility_by_source_type,
    }


# ----------------------------------------------------------------------
# Duplicate detection
# ----------------------------------------------------------------------


def _normalize_title(title: str) -> str:
    """Normalize a title for duplicate-detection comparisons.

    Args:
        title: The raw title text.

    Returns:
        str: A lower-cased title with punctuation and extra whitespace
            removed.
    """
    lowered = title.lower().strip()
    stripped = re.sub(r"[^\w\s]", "", lowered)
    return re.sub(r"\s+", " ", stripped)


def detect_duplicate_evidence(
    items: list[ProcessedEvidence],
) -> tuple[list[ProcessedEvidence], list[ProcessedEvidence]]:
    """Detect and separate duplicate evidence items.

    Deduplicates by DOI when available, falling back to normalized
    title. Intended as a secondary safety net for evidence packages
    that may have been assembled from multiple retrieval calls.

    Args:
        items: The processed evidence items to check.

    Returns:
        tuple[list[ProcessedEvidence], list[ProcessedEvidence]]: A
            tuple of (unique items, duplicate items), preserving the
            original relative order within each group.
    """
    seen_keys: set[str] = set()
    unique_items: list[ProcessedEvidence] = []
    duplicate_items: list[ProcessedEvidence] = []

    for item in items:
        key = f"doi:{item.doi.lower()}" if item.doi else f"title:{_normalize_title(item.title)}"

        if key in seen_keys:
            duplicate_items.append(item)
            continue

        seen_keys.add(key)
        unique_items.append(item)

    return unique_items, duplicate_items


# ----------------------------------------------------------------------
# Low-quality evidence filtering
# ----------------------------------------------------------------------


def filter_low_quality_evidence(
    items: list[ProcessedEvidence],
    assessments: list[EvidenceQualityAssessment],
    min_quality_score: float = DEFAULT_MIN_QUALITY_SCORE,
) -> tuple[list[ProcessedEvidence], list[ProcessedEvidence]]:
    """Split evidence items into accepted and rejected groups based on
    quality score.

    Args:
        items: The processed evidence items to filter.
        assessments: The corresponding quality assessments, in the same
            order as ``items``.
        min_quality_score: Minimum quality score required for
            acceptance. Defaults to ``DEFAULT_MIN_QUALITY_SCORE``.

    Returns:
        tuple[list[ProcessedEvidence], list[ProcessedEvidence]]: A
            tuple of (accepted items, rejected items).

    Raises:
        VerifierError: If ``items`` and ``assessments`` have mismatched
            lengths.
    """
    if len(items) != len(assessments):
        raise VerifierError(
            "Mismatched evidence items and quality assessments",
            details={"items": len(items), "assessments": len(assessments)},
        )

    accepted: list[ProcessedEvidence] = []
    rejected: list[ProcessedEvidence] = []

    for item, assessment in zip(items, assessments):
        if assessment.quality_score >= min_quality_score:
            accepted.append(item)
        else:
            rejected.append(item)

    return accepted, rejected


# ----------------------------------------------------------------------
# Cross-source consistency analysis
# ----------------------------------------------------------------------


def _pairwise_similarity(embeddings: np.ndarray) -> np.ndarray:
    """Compute a pairwise cosine similarity matrix for a batch of
    embeddings.

    Args:
        embeddings: An array of shape ``(n, d)`` containing embedding
            vectors.

    Returns:
        np.ndarray: A symmetric similarity matrix of shape ``(n, n)``.
    """
    norms = embeddings / (np.linalg.norm(embeddings, axis=1, keepdims=True) + 1e-10)
    return norms @ norms.T


def _compute_agreement_score(items: list[ProcessedEvidence]) -> float:
    """Compute the average pairwise semantic agreement among
    same-stance evidence items.

    Args:
        items: The evidence items to analyze (typically pre-filtered
            to a single stance group).

    Returns:
        float: The mean pairwise cosine similarity across all item
            pairs, or 1.0 if fewer than two items are present.
    """
    if len(items) < 2:
        return 1.0

    model = get_embedding_model()
    texts = [f"{item.title}. {item.summary}" for item in items]
    embeddings = model.encode(texts, convert_to_numpy=True)

    similarity_matrix = _pairwise_similarity(embeddings)
    upper_triangle_indices = np.triu_indices(len(items), k=1)
    pairwise_scores = similarity_matrix[upper_triangle_indices]

    if pairwise_scores.size == 0:
        return 1.0

    return round(float(np.mean(pairwise_scores)), 4)


def _detect_stance_contradictions(
    supporting: list[ProcessedEvidence], contradicting: list[ProcessedEvidence]
) -> list[ContradictionRecord]:
    """Detect high-similarity pairs between supporting and
    contradicting evidence, indicating a direct topical clash.

    Args:
        supporting: Evidence items classified as supporting the claim.
        contradicting: Evidence items classified as contradicting the
            claim.

    Returns:
        list[ContradictionRecord]: Detected contradiction records,
            sorted by descending semantic similarity.
    """
    if not supporting or not contradicting:
        return []

    model = get_embedding_model()
    supporting_texts = [f"{item.title}. {item.summary}" for item in supporting]
    contradicting_texts = [f"{item.title}. {item.summary}" for item in contradicting]

    supporting_embeddings = model.encode(supporting_texts, convert_to_numpy=True)
    contradicting_embeddings = model.encode(contradicting_texts, convert_to_numpy=True)

    supporting_norm = supporting_embeddings / (
        np.linalg.norm(supporting_embeddings, axis=1, keepdims=True) + 1e-10
    )
    contradicting_norm = contradicting_embeddings / (
        np.linalg.norm(contradicting_embeddings, axis=1, keepdims=True) + 1e-10
    )

    similarity_matrix = supporting_norm @ contradicting_norm.T

    records: list[ContradictionRecord] = []
    for i, j in np.ndindex(similarity_matrix.shape):
        score = float(similarity_matrix[i, j])
        if score >= CONTRADICTION_SIMILARITY_THRESHOLD:
            records.append(
                ContradictionRecord(
                    item_a_title=supporting[i].title,
                    item_b_title=contradicting[j].title,
                    semantic_similarity=round(score, 4),
                )
            )

    records.sort(key=lambda record: record.semantic_similarity, reverse=True)
    return records


def _classify_consensus_level(
    agreement_score: float, supporting_count: int, contradicting_count: int
) -> ConsensusLevel:
    """Classify the qualitative consensus level of an evidence set.

    Args:
        agreement_score: The computed average agreement score.
        supporting_count: Number of supporting evidence items.
        contradicting_count: Number of contradicting evidence items.

    Returns:
        ConsensusLevel: The classified consensus level.
    """
    total = supporting_count + contradicting_count

    if total == 0:
        return ConsensusLevel.INSUFFICIENT_EVIDENCE

    if contradicting_count == 0 and agreement_score >= HIGH_AGREEMENT_THRESHOLD:
        return ConsensusLevel.STRONG_CONSENSUS

    if contradicting_count == 0:
        return ConsensusLevel.MODERATE_CONSENSUS

    contradiction_ratio = contradicting_count / total
    if contradiction_ratio >= 0.4:
        return ConsensusLevel.CONFLICTING

    return ConsensusLevel.MIXED


def analyze_cross_source_consistency(
    items: list[ProcessedEvidence],
) -> ConsistencyAnalysisResult:
    """Analyze agreement and contradiction across an evidence set.

    Args:
        items: The accepted, processed evidence items to analyze.

    Returns:
        ConsistencyAnalysisResult: The consistency analysis result,
            including the agreement score, consensus classification,
            and any detected contradictions.
    """
    supporting = [item for item in items if item.stance == EvidenceStance.SUPPORTING]
    contradicting = [item for item in items if item.stance == EvidenceStance.CONTRADICTING]
    neutral = [item for item in items if item.stance == EvidenceStance.NEUTRAL]

    supporting_agreement = _compute_agreement_score(supporting)
    contradicting_agreement = _compute_agreement_score(contradicting)

    if supporting and contradicting:
        agreement_score = round((supporting_agreement + contradicting_agreement) / 2, 4)
    elif supporting:
        agreement_score = supporting_agreement
    elif contradicting:
        agreement_score = contradicting_agreement
    else:
        agreement_score = 0.0

    contradictions = _detect_stance_contradictions(supporting, contradicting)
    consensus_level = _classify_consensus_level(agreement_score, len(supporting), len(contradicting))

    return ConsistencyAnalysisResult(
        agreement_score=agreement_score,
        consensus_level=consensus_level,
        contradictions=contradictions,
        supporting_count=len(supporting),
        contradicting_count=len(contradicting),
        neutral_count=len(neutral),
    )


# ----------------------------------------------------------------------
# Consensus measurement
# ----------------------------------------------------------------------


def measure_consensus(consistency: ConsistencyAnalysisResult) -> dict[str, Any]:
    """Summarize consensus measurement from a consistency analysis
    result.

    Args:
        consistency: The consistency analysis result to summarize.

    Returns:
        dict[str, Any]: A dictionary with ``"consensus_level"``,
            ``"agreement_score"``, ``"support_ratio"`` (supporting
            share of stance-bearing evidence), and
            ``"contradiction_count"``.
    """
    total_stance_bearing = consistency.supporting_count + consistency.contradicting_count
    support_ratio = (
        round(consistency.supporting_count / total_stance_bearing, 4)
        if total_stance_bearing
        else 0.0
    )

    return {
        "consensus_level": consistency.consensus_level.value,
        "agreement_score": consistency.agreement_score,
        "support_ratio": support_ratio,
        "contradiction_count": len(consistency.contradictions),
    }


# ----------------------------------------------------------------------
# Verification metrics
# ----------------------------------------------------------------------


def compute_verification_metrics(
    items: list[ProcessedEvidence], assessments: list[EvidenceQualityAssessment]
) -> VerificationMetrics:
    """Compute aggregate verification metrics for an evidence set.

    Args:
        items: The processed evidence items.
        assessments: The corresponding quality assessments, in the
            same order as ``items``.

    Returns:
        VerificationMetrics: The aggregate verification metrics.
    """
    if not items:
        return VerificationMetrics(
            total_evidence_count=0,
            average_credibility=0.0,
            average_relevance=0.0,
            average_quality=0.0,
            high_credibility_ratio=0.0,
            source_diversity=0,
        )

    credibility_scores = [item.credibility_score for item in items]
    relevance_scores = [item.relevance_score for item in items]
    quality_scores = [assessment.quality_score for assessment in assessments]
    high_credibility_count = sum(1 for score in credibility_scores if score >= 0.75)
    distinct_sources = {item.source_type for item in items}

    return VerificationMetrics(
        total_evidence_count=len(items),
        average_credibility=round(sum(credibility_scores) / len(items), 4),
        average_relevance=round(sum(relevance_scores) / len(items), 4),
        average_quality=round(sum(quality_scores) / len(items), 4),
        high_credibility_ratio=round(high_credibility_count / len(items), 4),
        source_diversity=len(distinct_sources),
    )


# ----------------------------------------------------------------------
# Full validation/verification pipeline
# ----------------------------------------------------------------------


async def validate_evidence_package(
    package: EvidencePackage, min_quality_score: float = DEFAULT_MIN_QUALITY_SCORE
) -> VerificationResult:
    """Run the full evidence validation and verification process on an
    evidence package.

    Combines duplicate detection, quality assessment, low-quality
    filtering, cross-source consistency analysis, and aggregate metric
    computation. CPU-bound stages are executed in a worker thread to
    keep the event loop responsive.

    Args:
        package: The structured evidence package to validate.
        min_quality_score: Minimum quality score required for an item
            to be accepted. Defaults to ``DEFAULT_MIN_QUALITY_SCORE``.

    Returns:
        VerificationResult: The standardized verification result.

    Raises:
        VerifierError: If validation fails, or if the package contains
            no evidence at all.
    """
    all_items = [
        *package.supporting_evidence,
        *package.contradicting_evidence,
        *package.neutral_evidence,
    ]

    if not all_items:
        raise VerifierError(
            "Evidence package contains no evidence to validate",
            details={"claim_text": package.claim_text},
        )

    try:
        unique_items, duplicate_items = await asyncio.to_thread(
            detect_duplicate_evidence, all_items
        )

        assessments = await asyncio.to_thread(assess_evidence_quality_batch, unique_items)

        accepted, rejected_low_quality = await asyncio.to_thread(
            filter_low_quality_evidence, unique_items, assessments, min_quality_score
        )

        accepted_assessments = [
            assessment
            for item, assessment in zip(unique_items, assessments)
            if assessment.quality_score >= min_quality_score
        ]

        consistency = await asyncio.to_thread(analyze_cross_source_consistency, accepted)
        metrics = await asyncio.to_thread(compute_verification_metrics, accepted, accepted_assessments)
    except VerifierError:
        raise
    except Exception as exc:
        raise VerifierError(
            "Failed to validate evidence package",
            details={"claim_text": package.claim_text, "error": str(exc)},
        ) from exc

    logger.info(
        "Validated evidence package | claim=%.60s | accepted=%s | rejected=%s | consensus=%s",
        package.claim_text,
        len(accepted),
        len(rejected_low_quality) + len(duplicate_items),
        consistency.consensus_level.value,
    )

    return VerificationResult(
        claim_text=package.claim_text,
        accepted_evidence=accepted,
        rejected_evidence=[*duplicate_items, *rejected_low_quality],
        quality_assessments=accepted_assessments,
        consistency=consistency,
        metrics=metrics,
    )