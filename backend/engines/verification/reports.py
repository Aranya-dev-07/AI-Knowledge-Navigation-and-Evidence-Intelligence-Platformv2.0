"""Structured verification report generation.

Assembles the final, export-ready output of the Verification &
Explainable Intelligence Engine: an executive summary, verification
outcome, confidence metrics, supporting/contradicting evidence
sections, evidence quality summary, explainable reasoning summary, and
fully integrated citations. Consumes the outputs of ``verifier.py`` and
``reasoning.py``.
"""

from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any

from core.system import get_logger
from database.models import VerificationVerdict
from engines.evidence.citations import Citation, CitationStyle, generate_reference_list
from engines.evidence.processing import ProcessedEvidence
from engines.verification.reasoning import ReasoningResult
from engines.verification.verifier import ConsensusLevel, VerificationResult

logger = get_logger("trustlens.engine")


# ----------------------------------------------------------------------
# Citable adapter for ProcessedEvidence
# ----------------------------------------------------------------------


@dataclass
class _CitableEvidence:
    """Adapts a ``ProcessedEvidence`` item to the citation module's
    ``CitableItem`` protocol (title, authors, url, doi, published_at).
    """

    title: str
    authors: list[str]
    url: str | None
    doi: str | None
    published_at: str | None


def _to_citable(item: ProcessedEvidence) -> _CitableEvidence:
    """Convert a processed evidence item into a citable adapter.

    Args:
        item: The processed evidence item to adapt.

    Returns:
        _CitableEvidence: An adapter exposing the fields required for
            citation formatting.
    """
    return _CitableEvidence(
        title=item.title,
        authors=list(item.metadata.get("authors", []) or []),
        url=item.url,
        doi=item.doi,
        published_at=item.metadata.get("published_at"),
    )


# ----------------------------------------------------------------------
# Standardized report models
# ----------------------------------------------------------------------


@dataclass
class EvidenceReportEntry:
    """A single evidence item as presented within a verification
    report.

    Attributes:
        title: The evidence item's title.
        summary: An excerpt/summary of the evidence content.
        source_type: Which repository/provider the evidence came from.
        credibility_score: The item's credibility score.
        relevance_score: The item's relevance score.
        url: A canonical URL for the item, if available.
        citation: The formatted citation for this item, if generated.
    """

    title: str
    summary: str
    source_type: str
    credibility_score: float
    relevance_score: float
    url: str | None
    citation: str | None = None


@dataclass
class ConfidenceMetrics:
    """Confidence and uncertainty metrics presented within a
    verification report.

    Attributes:
        confidence_score: The calibrated overall confidence score.
        confidence_level: The qualitative confidence band.
        uncertainty_score: The complementary uncertainty score.
        contributing_factors: Human-readable factors behind the score.
    """

    confidence_score: float
    confidence_level: str
    uncertainty_score: float
    contributing_factors: list[str]


@dataclass
class EvidenceQualitySummary:
    """Summary of evidence quality across the verification result.

    Attributes:
        total_evidence_count: Total number of evidence items retained.
        average_credibility: Mean credibility score across all items.
        average_relevance: Mean relevance score across all items.
        average_quality: Mean quality score across all items.
        high_credibility_ratio: Fraction of items considered highly
            credible.
        source_diversity: Number of distinct source types represented.
        rejected_count: Number of evidence items rejected during
            validation.
    """

    total_evidence_count: int
    average_credibility: float
    average_relevance: float
    average_quality: float
    high_credibility_ratio: float
    source_diversity: int
    rejected_count: int


@dataclass
class ReasoningSummary:
    """Summary of the explainable reasoning process for a verification
    report.

    Attributes:
        reasoning_steps: Short descriptions of each reasoning step, in
            order.
        information_gaps: Descriptions of detected information gaps.
        justification: The full, transparent justification narrative.
    """

    reasoning_steps: list[dict[str, Any]]
    information_gaps: list[dict[str, Any]]
    justification: str


@dataclass
class VerificationReport:
    """The complete, standardized, export-ready verification report.

    Attributes:
        claim_text: The claim this report was generated for.
        verdict: The final verification verdict.
        consensus_level: The cross-source consensus classification.
        executive_summary: A short, high-level summary of the finding.
        confidence: The confidence and uncertainty metrics.
        supporting_evidence: Report entries for supporting evidence.
        contradicting_evidence: Report entries for contradicting
            evidence.
        quality_summary: Aggregate evidence quality metrics.
        reasoning_summary: Summary of the explainable reasoning
            process.
        citations: Formatted reference list for all cited evidence.
        generated_at: Timestamp when the report was generated.
    """

    claim_text: str
    verdict: VerificationVerdict
    consensus_level: ConsensusLevel
    executive_summary: str
    confidence: ConfidenceMetrics
    supporting_evidence: list[EvidenceReportEntry]
    contradicting_evidence: list[EvidenceReportEntry]
    quality_summary: EvidenceQualitySummary
    reasoning_summary: ReasoningSummary
    citations: list[Citation]
    generated_at: datetime = field(
        default_factory=lambda: datetime.now(timezone.utc)
    )

    def to_dict(self) -> dict[str, Any]:
        """Convert this verification report into a plain,
        JSON-serializable, export-ready dictionary.

        Returns:
            dict[str, Any]: A fully serialized dictionary
                representation of the report.
        """
        return {
            "claim_text": self.claim_text,
            "verdict": self.verdict.value,
            "consensus_level": self.consensus_level.value,
            "executive_summary": self.executive_summary,
            "confidence": {
                "confidence_score": self.confidence.confidence_score,
                "confidence_level": self.confidence.confidence_level,
                "uncertainty_score": self.confidence.uncertainty_score,
                "contributing_factors": self.confidence.contributing_factors,
            },
            "supporting_evidence": [vars(entry) for entry in self.supporting_evidence],
            "contradicting_evidence": [vars(entry) for entry in self.contradicting_evidence],
            "quality_summary": vars(self.quality_summary),
            "reasoning_summary": {
                "reasoning_steps": self.reasoning_summary.reasoning_steps,
                "information_gaps": self.reasoning_summary.information_gaps,
                "justification": self.reasoning_summary.justification,
            },
            "citations": [citation.to_dict() for citation in self.citations],
            "generated_at": self.generated_at.isoformat(),
        }


# ----------------------------------------------------------------------
# Verification outcome
# ----------------------------------------------------------------------


def determine_verdict(
    result: VerificationResult, reasoning: ReasoningResult
) -> VerificationVerdict:
    """Determine the final verification verdict from the validated
    evidence and reasoning.

    The verdict is derived strictly from measured signals (consensus
    level, confidence score, and evidence balance) rather than
    independent model judgment.

    Args:
        result: The validated verification result.
        reasoning: The explainable reasoning result.

    Returns:
        VerificationVerdict: The determined verdict.
    """
    if result.metrics.total_evidence_count == 0:
        return VerificationVerdict.UNVERIFIED

    consensus = result.consistency.consensus_level
    confidence_score = reasoning.confidence.score
    supporting = result.consistency.supporting_count
    contradicting = result.consistency.contradicting_count

    if confidence_score < 0.35:
        return VerificationVerdict.UNVERIFIED

    if consensus == ConsensusLevel.CONFLICTING:
        return VerificationVerdict.MISLEADING

    if consensus == ConsensusLevel.STRONG_CONSENSUS and supporting > 0 and contradicting == 0:
        return VerificationVerdict.TRUE

    if consensus == ConsensusLevel.STRONG_CONSENSUS and contradicting > 0 and supporting == 0:
        return VerificationVerdict.FALSE

    if consensus in {ConsensusLevel.MODERATE_CONSENSUS, ConsensusLevel.MIXED}:
        return VerificationVerdict.PARTIALLY_TRUE

    return VerificationVerdict.UNVERIFIED


# ----------------------------------------------------------------------
# Executive summary
# ----------------------------------------------------------------------

_VERDICT_PHRASES: dict[VerificationVerdict, str] = {
    VerificationVerdict.TRUE: "is well supported by the available evidence",
    VerificationVerdict.FALSE: "is contradicted by the available evidence",
    VerificationVerdict.PARTIALLY_TRUE: "is partially supported, with mixed evidence",
    VerificationVerdict.MISLEADING: "is disputed, with conflicting evidence from credible sources",
    VerificationVerdict.UNVERIFIED: "could not be conclusively verified with the available evidence",
}


def build_executive_summary(
    claim_text: str,
    verdict: VerificationVerdict,
    result: VerificationResult,
    reasoning: ReasoningResult,
) -> str:
    """Build a short, high-level executive summary of the verification
    finding.

    Args:
        claim_text: The claim being reported on.
        verdict: The determined verification verdict.
        result: The validated verification result.
        reasoning: The explainable reasoning result.

    Returns:
        str: A concise, plain-language executive summary.
    """
    phrase = _VERDICT_PHRASES.get(verdict, "could not be conclusively verified")

    return (
        f'The claim "{claim_text}" {phrase}, based on '
        f"{result.metrics.total_evidence_count} evidence item(s) from "
        f"{result.metrics.source_diversity} source type(s). "
        f"Confidence in this assessment is {reasoning.confidence.level.value.replace('_', ' ')} "
        f"(score: {reasoning.confidence.score})."
    )


# ----------------------------------------------------------------------
# Confidence metrics section
# ----------------------------------------------------------------------


def build_confidence_metrics(reasoning: ReasoningResult) -> ConfidenceMetrics:
    """Build the confidence metrics section of a verification report.

    Args:
        reasoning: The explainable reasoning result.

    Returns:
        ConfidenceMetrics: The report's confidence metrics section.
    """
    return ConfidenceMetrics(
        confidence_score=reasoning.confidence.score,
        confidence_level=reasoning.confidence.level.value,
        uncertainty_score=reasoning.confidence.uncertainty_score,
        contributing_factors=reasoning.confidence.contributing_factors,
    )


# ----------------------------------------------------------------------
# Supporting / contradicting evidence sections
# ----------------------------------------------------------------------


def build_evidence_entries(
    items: list[ProcessedEvidence], citation_lookup: dict[str, Citation]
) -> list[EvidenceReportEntry]:
    """Build report-ready evidence entries for a group of evidence
    items.

    Args:
        items: The evidence items to include in the report.
        citation_lookup: A mapping of evidence title to its formatted
            citation, used to attach citations to each entry.

    Returns:
        list[EvidenceReportEntry]: The formatted evidence entries.
    """
    entries: list[EvidenceReportEntry] = []

    for item in items:
        citation = citation_lookup.get(item.title)
        entries.append(
            EvidenceReportEntry(
                title=item.title,
                summary=item.summary,
                source_type=item.source_type.value,
                credibility_score=item.credibility_score,
                relevance_score=item.relevance_score,
                url=item.url,
                citation=citation.formatted if citation else None,
            )
        )

    return entries


# ----------------------------------------------------------------------
# Evidence quality summary
# ----------------------------------------------------------------------


def build_quality_summary(result: VerificationResult) -> EvidenceQualitySummary:
    """Build the evidence quality summary section of a verification
    report.

    Args:
        result: The validated verification result.

    Returns:
        EvidenceQualitySummary: The report's quality summary section.
    """
    return EvidenceQualitySummary(
        total_evidence_count=result.metrics.total_evidence_count,
        average_credibility=result.metrics.average_credibility,
        average_relevance=result.metrics.average_relevance,
        average_quality=result.metrics.average_quality,
        high_credibility_ratio=result.metrics.high_credibility_ratio,
        source_diversity=result.metrics.source_diversity,
        rejected_count=len(result.rejected_evidence),
    )


# ----------------------------------------------------------------------
# Explainable reasoning summary
# ----------------------------------------------------------------------


def build_reasoning_summary(reasoning: ReasoningResult) -> ReasoningSummary:
    """Build the explainable reasoning summary section of a
    verification report.

    Args:
        reasoning: The explainable reasoning result.

    Returns:
        ReasoningSummary: The report's reasoning summary section.
    """
    reasoning_steps = [
        {
            "step_number": step.step_number,
            "title": step.title,
            "description": step.description,
            "evidence_refs": step.evidence_refs,
        }
        for step in reasoning.reasoning_chain
    ]

    information_gaps = [
        {"gap_type": gap.gap_type.value, "description": gap.description, "severity": gap.severity}
        for gap in reasoning.information_gaps
    ]

    return ReasoningSummary(
        reasoning_steps=reasoning_steps,
        information_gaps=information_gaps,
        justification=reasoning.justification,
    )


# ----------------------------------------------------------------------
# Citation integration
# ----------------------------------------------------------------------


def build_citations(
    items: list[ProcessedEvidence], style: CitationStyle = CitationStyle.APA
) -> tuple[list[Citation], dict[str, Citation]]:
    """Generate a formatted reference list for a set of evidence items.

    Args:
        items: The evidence items to cite.
        style: The citation style to use. Defaults to
            ``CitationStyle.APA``.

    Returns:
        tuple[list[Citation], dict[str, Citation]]: A tuple of the
            ordered reference list and a lookup of title to citation,
            for attaching citations to individual evidence entries.
    """
    if not items:
        return [], {}

    adapters = [_to_citable(item) for item in items]
    citations = generate_reference_list(adapters, style)

    lookup = {citation.title: citation for citation in citations}

    return citations, lookup


# ----------------------------------------------------------------------
# Full report generation pipeline
# ----------------------------------------------------------------------


def generate_verification_report(
    result: VerificationResult,
    reasoning: ReasoningResult,
    citation_style: CitationStyle = CitationStyle.APA,
) -> VerificationReport:
    """Generate the complete, standardized, export-ready verification
    report.

    Args:
        result: The validated verification result.
        reasoning: The explainable reasoning result generated from
            ``result``.
        citation_style: The citation style to use for the reference
            list. Defaults to ``CitationStyle.APA``.

    Returns:
        VerificationReport: The complete verification report.
    """
    verdict = determine_verdict(result, reasoning)

    citations, citation_lookup = build_citations(result.accepted_evidence, citation_style)

    supporting_items = [
        item for item in result.accepted_evidence if item.stance.value == "supporting"
    ]
    contradicting_items = [
        item for item in result.accepted_evidence if item.stance.value == "contradicting"
    ]

    report = VerificationReport(
        claim_text=result.claim_text,
        verdict=verdict,
        consensus_level=result.consistency.consensus_level,
        executive_summary=build_executive_summary(result.claim_text, verdict, result, reasoning),
        confidence=build_confidence_metrics(reasoning),
        supporting_evidence=build_evidence_entries(supporting_items, citation_lookup),
        contradicting_evidence=build_evidence_entries(contradicting_items, citation_lookup),
        quality_summary=build_quality_summary(result),
        reasoning_summary=build_reasoning_summary(reasoning),
        citations=citations,
    )

    logger.info(
        "Generated verification report | claim=%.60s | verdict=%s | confidence=%s",
        result.claim_text,
        verdict.value,
        reasoning.confidence.score,
    )

    return report