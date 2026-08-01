"""Explainable reasoning over validated evidence.

Implements the reasoning layer of the Verification & Explainable
Intelligence Engine: evidence synthesis, multi-step traceable
reasoning, supporting/contradicting evidence analysis, information gap
detection, confidence and uncertainty estimation, and transparent
justification generation. Every output is derived strictly from the
validated evidence produced by ``verifier.py`` — no facts are inferred
beyond what the evidence supports.
"""

import asyncio
from dataclasses import dataclass, field
from enum import StrEnum
from typing import Any

from core.system import get_logger
from engines.evidence.processing import ProcessedEvidence
from engines.verification.verifier import VerificationResult

logger = get_logger("trustlens.engine")


# ----------------------------------------------------------------------
# Structured reasoning objects
# ----------------------------------------------------------------------


class GapType(StrEnum):
    """Categories of information gaps that can be detected in an
    evidence set.
    """

    NO_EVIDENCE = "no_evidence"
    INSUFFICIENT_EVIDENCE = "insufficient_evidence"
    LOW_SOURCE_DIVERSITY = "low_source_diversity"
    ONE_SIDED_EVIDENCE = "one_sided_evidence"
    LOW_AVERAGE_CREDIBILITY = "low_average_credibility"
    NO_RECENT_EVIDENCE = "no_recent_evidence"


class ConfidenceLevel(StrEnum):
    """Qualitative confidence bands derived from the numeric confidence
    score.
    """

    VERY_HIGH = "very_high"
    HIGH = "high"
    MODERATE = "moderate"
    LOW = "low"
    VERY_LOW = "very_low"


@dataclass
class EvidenceSynthesis:
    """A synthesized summary of one stance group of evidence.

    Attributes:
        stance_label: Which group this synthesis describes (e.g.
            ``"supporting"``, ``"contradicting"``).
        item_count: Number of evidence items in this group.
        average_credibility: Mean credibility score across the group.
        average_relevance: Mean relevance score across the group.
        key_sources: Titles of the highest-credibility items in the
            group, used as representative citations.
    """

    stance_label: str
    item_count: int
    average_credibility: float
    average_relevance: float
    key_sources: list[str]


@dataclass
class InformationGap:
    """A detected gap or limitation in the available evidence.

    Attributes:
        gap_type: The category of gap detected.
        description: A plain-language, evidence-grounded description of
            the gap.
        severity: Qualitative severity of the gap (``"low"``,
            ``"medium"``, ``"high"``).
    """

    gap_type: GapType
    description: str
    severity: str


@dataclass
class ReasoningStep:
    """A single, traceable step in the reasoning chain.

    Attributes:
        step_number: The step's position in the reasoning sequence.
        title: A short label for the step (e.g. ``"Evidence Volume"``).
        description: A plain-language explanation of what was assessed
            and why it matters, grounded in the referenced evidence.
        evidence_refs: Titles of evidence items this step draws its
            conclusion from, for traceability.
    """

    step_number: int
    title: str
    description: str
    evidence_refs: list[str] = field(default_factory=list)


@dataclass
class ConfidenceEstimate:
    """A calibrated confidence estimate derived from the evidence.

    Attributes:
        score: The numeric confidence score (0.0-1.0).
        level: The qualitative confidence band.
        uncertainty_score: The complementary uncertainty score
            (0.0-1.0), reflecting sparsity, conflict, and low quality.
        contributing_factors: Human-readable factors that influenced
            the confidence score, for transparency.
    """

    score: float
    level: ConfidenceLevel
    uncertainty_score: float
    contributing_factors: list[str]


@dataclass
class ReasoningResult:
    """The full, structured output of the explainable reasoning
    process.

    Attributes:
        claim_text: The claim being reasoned about.
        supporting_synthesis: Synthesis of supporting evidence.
        contradicting_synthesis: Synthesis of contradicting evidence.
        reasoning_chain: The ordered, traceable reasoning steps.
        information_gaps: Detected gaps or limitations in the evidence.
        confidence: The calibrated confidence estimate.
        justification: The final, transparent justification narrative.
    """

    claim_text: str
    supporting_synthesis: EvidenceSynthesis
    contradicting_synthesis: EvidenceSynthesis
    reasoning_chain: list[ReasoningStep]
    information_gaps: list[InformationGap]
    confidence: ConfidenceEstimate
    justification: str

    def to_dict(self) -> dict[str, Any]:
        """Convert this reasoning result into a plain, JSON-serializable
        dictionary.

        Returns:
            dict[str, Any]: A dictionary representation of the
                reasoning result.
        """
        return {
            "claim_text": self.claim_text,
            "supporting_synthesis": vars(self.supporting_synthesis),
            "contradicting_synthesis": vars(self.contradicting_synthesis),
            "reasoning_chain": [vars(step) for step in self.reasoning_chain],
            "information_gaps": [
                {"gap_type": gap.gap_type.value, "description": gap.description, "severity": gap.severity}
                for gap in self.information_gaps
            ],
            "confidence": {
                "score": self.confidence.score,
                "level": self.confidence.level.value,
                "uncertainty_score": self.confidence.uncertainty_score,
                "contributing_factors": self.confidence.contributing_factors,
            },
            "justification": self.justification,
        }


# ----------------------------------------------------------------------
# Evidence synthesis
# ----------------------------------------------------------------------


def _synthesize_group(items: list[ProcessedEvidence], stance_label: str) -> EvidenceSynthesis:
    """Synthesize a summary for a single stance group of evidence.

    Args:
        items: The evidence items belonging to this stance group.
        stance_label: A label identifying the group (e.g.
            ``"supporting"``).

    Returns:
        EvidenceSynthesis: The synthesized group summary.
    """
    if not items:
        return EvidenceSynthesis(
            stance_label=stance_label,
            item_count=0,
            average_credibility=0.0,
            average_relevance=0.0,
            key_sources=[],
        )

    average_credibility = round(sum(item.credibility_score for item in items) / len(items), 4)
    average_relevance = round(sum(item.relevance_score for item in items) / len(items), 4)

    ranked = sorted(items, key=lambda item: item.credibility_score, reverse=True)
    key_sources = [item.title for item in ranked[:3]]

    return EvidenceSynthesis(
        stance_label=stance_label,
        item_count=len(items),
        average_credibility=average_credibility,
        average_relevance=average_relevance,
        key_sources=key_sources,
    )


def synthesize_supporting_evidence(items: list[ProcessedEvidence]) -> EvidenceSynthesis:
    """Synthesize a summary of supporting evidence.

    Args:
        items: Evidence items classified as supporting the claim.

    Returns:
        EvidenceSynthesis: The synthesized summary.
    """
    return _synthesize_group(items, "supporting")


def synthesize_contradicting_evidence(items: list[ProcessedEvidence]) -> EvidenceSynthesis:
    """Synthesize a summary of contradicting evidence.

    Args:
        items: Evidence items classified as contradicting the claim.

    Returns:
        EvidenceSynthesis: The synthesized summary.
    """
    return _synthesize_group(items, "contradicting")


# ----------------------------------------------------------------------
# Information gap detection
# ----------------------------------------------------------------------


def detect_information_gaps(result: VerificationResult) -> list[InformationGap]:
    """Detect gaps and limitations in the validated evidence set.

    Args:
        result: The verification result to analyze.

    Returns:
        list[InformationGap]: The detected information gaps, if any.
    """
    gaps: list[InformationGap] = []
    metrics = result.metrics

    if metrics.total_evidence_count == 0:
        gaps.append(
            InformationGap(
                gap_type=GapType.NO_EVIDENCE,
                description="No evidence was found or retained for this claim.",
                severity="high",
            )
        )
        return gaps

    if metrics.total_evidence_count < 3:
        gaps.append(
            InformationGap(
                gap_type=GapType.INSUFFICIENT_EVIDENCE,
                description=(
                    f"Only {metrics.total_evidence_count} evidence item(s) were retained, "
                    "which may not be enough to draw a reliable conclusion."
                ),
                severity="medium",
            )
        )

    if metrics.source_diversity <= 1:
        gaps.append(
            InformationGap(
                gap_type=GapType.LOW_SOURCE_DIVERSITY,
                description="Evidence was drawn from only one type of source, limiting cross-validation.",
                severity="medium",
            )
        )

    if result.consistency.supporting_count == 0 or result.consistency.contradicting_count == 0:
        present_side = "supporting" if result.consistency.supporting_count else "contradicting"
        if result.consistency.supporting_count or result.consistency.contradicting_count:
            gaps.append(
                InformationGap(
                    gap_type=GapType.ONE_SIDED_EVIDENCE,
                    description=(
                        f"Only {present_side} evidence was found; no opposing evidence "
                        "was retrieved to compare against."
                    ),
                    severity="low",
                )
            )

    if metrics.average_credibility < 0.5:
        gaps.append(
            InformationGap(
                gap_type=GapType.LOW_AVERAGE_CREDIBILITY,
                description=(
                    f"The average source credibility ({metrics.average_credibility}) is low, "
                    "reducing confidence in the overall assessment."
                ),
                severity="high",
            )
        )

    return gaps


# ----------------------------------------------------------------------
# Confidence & uncertainty estimation
# ----------------------------------------------------------------------


def _confidence_level_from_score(score: float) -> ConfidenceLevel:
    """Map a numeric confidence score to a qualitative confidence band.

    Args:
        score: The numeric confidence score (0.0-1.0).

    Returns:
        ConfidenceLevel: The corresponding qualitative band.
    """
    if score >= 0.85:
        return ConfidenceLevel.VERY_HIGH
    if score >= 0.7:
        return ConfidenceLevel.HIGH
    if score >= 0.5:
        return ConfidenceLevel.MODERATE
    if score >= 0.3:
        return ConfidenceLevel.LOW
    return ConfidenceLevel.VERY_LOW


def estimate_uncertainty(result: VerificationResult, gaps: list[InformationGap]) -> float:
    """Estimate the uncertainty associated with a verification result.

    Uncertainty increases with evidence sparsity, low source diversity,
    low agreement between sources, and the presence of detected
    information gaps.

    Args:
        result: The verification result to analyze.
        gaps: Previously detected information gaps for this result.

    Returns:
        float: An uncertainty score in the range 0.0-1.0, rounded to 4
            decimal places.
    """
    metrics = result.metrics

    if metrics.total_evidence_count == 0:
        return 1.0

    sparsity_penalty = max(0.0, 1.0 - min(metrics.total_evidence_count, 5) / 5)
    diversity_penalty = max(0.0, 1.0 - metrics.source_diversity / 3)
    disagreement_penalty = max(0.0, 1.0 - result.consistency.agreement_score)
    gap_penalty = min(1.0, len(gaps) * 0.12)

    uncertainty = (
        sparsity_penalty * 0.3
        + diversity_penalty * 0.2
        + disagreement_penalty * 0.25
        + gap_penalty * 0.25
    )

    return round(min(1.0, uncertainty), 4)


def estimate_confidence(
    result: VerificationResult, gaps: list[InformationGap]
) -> ConfidenceEstimate:
    """Estimate a calibrated confidence score for a verification
    result.

    Confidence is derived entirely from evidence-based signals
    (credibility, agreement, source diversity) rather than model
    self-assessed certainty.

    Args:
        result: The verification result to analyze.
        gaps: Previously detected information gaps for this result.

    Returns:
        ConfidenceEstimate: The calibrated confidence estimate.
    """
    metrics = result.metrics
    uncertainty_score = estimate_uncertainty(result, gaps)

    if metrics.total_evidence_count == 0:
        return ConfidenceEstimate(
            score=0.0,
            level=ConfidenceLevel.VERY_LOW,
            uncertainty_score=1.0,
            contributing_factors=["No evidence was available to assess this claim."],
        )

    base_score = (
        metrics.average_credibility * 0.4
        + result.consistency.agreement_score * 0.3
        + metrics.average_quality * 0.3
    )
    calibrated_score = round(max(0.0, min(1.0, base_score * (1.0 - uncertainty_score * 0.5))), 4)

    factors: list[str] = [
        f"Average source credibility of {metrics.average_credibility}",
        f"Cross-source agreement score of {result.consistency.agreement_score}",
        f"{metrics.total_evidence_count} evidence item(s) considered across "
        f"{metrics.source_diversity} source type(s)",
    ]
    if result.consistency.contradictions:
        factors.append(
            f"{len(result.consistency.contradictions)} direct contradiction(s) detected between sources"
        )
    if gaps:
        factors.append(f"{len(gaps)} information gap(s) identified")

    return ConfidenceEstimate(
        score=calibrated_score,
        level=_confidence_level_from_score(calibrated_score),
        uncertainty_score=uncertainty_score,
        contributing_factors=factors,
    )


# ----------------------------------------------------------------------
# Traceable reasoning chain
# ----------------------------------------------------------------------


def build_reasoning_chain(
    result: VerificationResult,
    supporting_synthesis: EvidenceSynthesis,
    contradicting_synthesis: EvidenceSynthesis,
    gaps: list[InformationGap],
) -> list[ReasoningStep]:
    """Build the ordered, traceable multi-step reasoning chain.

    Each step's conclusion is derived directly from the evidence and
    metrics passed in — no step introduces information not already
    present in the verification result.

    Args:
        result: The verification result being reasoned about.
        supporting_synthesis: Synthesis of supporting evidence.
        contradicting_synthesis: Synthesis of contradicting evidence.
        gaps: Previously detected information gaps.

    Returns:
        list[ReasoningStep]: The ordered reasoning steps.
    """
    steps: list[ReasoningStep] = []
    metrics = result.metrics

    steps.append(
        ReasoningStep(
            step_number=1,
            title="Evidence Volume and Diversity",
            description=(
                f"{metrics.total_evidence_count} evidence item(s) were retained from "
                f"{metrics.source_diversity} distinct source type(s) after quality filtering."
            ),
            evidence_refs=[],
        )
    )

    steps.append(
        ReasoningStep(
            step_number=2,
            title="Supporting Evidence Review",
            description=(
                f"{supporting_synthesis.item_count} item(s) support the claim, with an average "
                f"credibility of {supporting_synthesis.average_credibility} and relevance of "
                f"{supporting_synthesis.average_relevance}."
                if supporting_synthesis.item_count
                else "No supporting evidence was found for this claim."
            ),
            evidence_refs=supporting_synthesis.key_sources,
        )
    )

    steps.append(
        ReasoningStep(
            step_number=3,
            title="Contradicting Evidence Review",
            description=(
                f"{contradicting_synthesis.item_count} item(s) contradict the claim, with an average "
                f"credibility of {contradicting_synthesis.average_credibility} and relevance of "
                f"{contradicting_synthesis.average_relevance}."
                if contradicting_synthesis.item_count
                else "No contradicting evidence was found for this claim."
            ),
            evidence_refs=contradicting_synthesis.key_sources,
        )
    )

    steps.append(
        ReasoningStep(
            step_number=4,
            title="Cross-Source Consistency",
            description=(
                f"The evidence shows a '{result.consistency.consensus_level.value}' pattern, with an "
                f"agreement score of {result.consistency.agreement_score} and "
                f"{len(result.consistency.contradictions)} direct contradiction(s) detected between "
                "supporting and contradicting sources."
            ),
            evidence_refs=[
                c.item_a_title for c in result.consistency.contradictions[:3]
            ],
        )
    )

    if gaps:
        steps.append(
            ReasoningStep(
                step_number=5,
                title="Information Gaps",
                description=(
                    "The following limitations were identified in the available evidence: "
                    + "; ".join(gap.description for gap in gaps)
                ),
                evidence_refs=[],
            )
        )

    return steps


# ----------------------------------------------------------------------
# Transparent justification generation
# ----------------------------------------------------------------------


def generate_justification(
    result: VerificationResult,
    supporting_synthesis: EvidenceSynthesis,
    contradicting_synthesis: EvidenceSynthesis,
    confidence: ConfidenceEstimate,
    gaps: list[InformationGap],
) -> str:
    """Generate a transparent, evidence-grounded justification
    narrative.

    The narrative is assembled from the structured signals already
    computed (synthesis, consensus, confidence, gaps) rather than
    freely generated, so it never states anything not already
    supported by the evidence.

    Args:
        result: The verification result being explained.
        supporting_synthesis: Synthesis of supporting evidence.
        contradicting_synthesis: Synthesis of contradicting evidence.
        confidence: The calibrated confidence estimate.
        gaps: Detected information gaps.

    Returns:
        str: The assembled justification narrative.
    """
    if result.metrics.total_evidence_count == 0:
        return (
            "No evidence could be retrieved or validated for this claim, so no assessment "
            "can be made. This does not indicate the claim is false — only that supporting "
            "or contradicting evidence was not found through the available sources."
        )

    sentences: list[str] = [
        f"Based on {result.metrics.total_evidence_count} evidence item(s) from "
        f"{result.metrics.source_diversity} source type(s), this assessment carries "
        f"{confidence.level.value.replace('_', ' ')} confidence "
        f"(score: {confidence.score})."
    ]

    if supporting_synthesis.item_count:
        sentences.append(
            f"{supporting_synthesis.item_count} source(s) support the claim, including: "
            f"{', '.join(supporting_synthesis.key_sources)}."
        )

    if contradicting_synthesis.item_count:
        sentences.append(
            f"{contradicting_synthesis.item_count} source(s) contradict the claim, including: "
            f"{', '.join(contradicting_synthesis.key_sources)}."
        )

    sentences.append(
        f"Overall, the evidence shows a '{result.consistency.consensus_level.value.replace('_', ' ')}' "
        f"pattern with a cross-source agreement score of {result.consistency.agreement_score}."
    )

    if gaps:
        sentences.append(
            "Limitations in the available evidence were identified: "
            + " ".join(gap.description for gap in gaps)
        )

    sentences.append(
        "This assessment reflects the evidence currently available and is not a definitive "
        "verdict; users are encouraged to review the cited sources directly."
    )

    return " ".join(sentences)


# ----------------------------------------------------------------------
# Full reasoning pipeline
# ----------------------------------------------------------------------


def generate_reasoning(result: VerificationResult) -> ReasoningResult:
    """Run the full explainable reasoning process over a verification
    result.

    Args:
        result: The validated verification result to reason about.

    Returns:
        ReasoningResult: The complete, structured reasoning output.
    """
    supporting_items = [
        item for item in result.accepted_evidence if item.stance.value == "supporting"
    ]
    contradicting_items = [
        item for item in result.accepted_evidence if item.stance.value == "contradicting"
    ]

    supporting_synthesis = synthesize_supporting_evidence(supporting_items)
    contradicting_synthesis = synthesize_contradicting_evidence(contradicting_items)

    gaps = detect_information_gaps(result)
    confidence = estimate_confidence(result, gaps)
    reasoning_chain = build_reasoning_chain(
        result, supporting_synthesis, contradicting_synthesis, gaps
    )
    justification = generate_justification(
        result, supporting_synthesis, contradicting_synthesis, confidence, gaps
    )

    logger.info(
        "Generated reasoning | claim=%.60s | confidence=%s | gaps=%s",
        result.claim_text,
        confidence.score,
        len(gaps),
    )

    return ReasoningResult(
        claim_text=result.claim_text,
        supporting_synthesis=supporting_synthesis,
        contradicting_synthesis=contradicting_synthesis,
        reasoning_chain=reasoning_chain,
        information_gaps=gaps,
        confidence=confidence,
        justification=justification,
    )


async def generate_reasoning_async(result: VerificationResult) -> ReasoningResult:
    """Async wrapper around ``generate_reasoning`` for use within async
    orchestration pipelines.

    Args:
        result: The validated verification result to reason about.

    Returns:
        ReasoningResult: The complete, structured reasoning output.
    """
    return await asyncio.to_thread(generate_reasoning, result)