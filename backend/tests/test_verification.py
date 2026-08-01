"""Unit tests for the Verification & Explainable Intelligence Engine.

Covers evidence validation, source credibility evaluation, consistency
analysis, contradiction detection, explainable reasoning, confidence
estimation, verification report generation, full pipeline execution,
and the verification service layer. All heavy ML dependencies and the
database are mocked so these tests run without model downloads or a
real database connection.
"""

import uuid
from unittest.mock import AsyncMock, MagicMock, patch

import numpy as np
import pytest

from database.models import VerificationVerdict
from database.schemas import BatchVerificationRequest, VerificationRequest
from engines.evidence.pipeline import EvidencePackage
from engines.evidence.processing import EvidenceStance, ProcessedEvidence
from engines.evidence.retrieval import EvidenceSourceType
from engines.verification.pipeline import (
    VerificationPackage,
    VerificationPipelineError,
    VerificationPipelineStage,
    run_verification_pipeline,
)
from engines.verification.reasoning import (
    ConfidenceLevel,
    GapType,
    ReasoningResult,
    detect_information_gaps,
    estimate_confidence,
    estimate_uncertainty,
    generate_reasoning,
)
from engines.verification.reports import determine_verdict, generate_verification_report
from engines.verification.verifier import (
    ConsensusLevel,
    VerificationResult,
    VerifierError,
    _classify_consensus_level,
    analyze_cross_source_consistency,
    assess_evidence_quality,
    detect_duplicate_evidence,
    evaluate_source_credibility,
    validate_evidence_package,
)
from services.verification_service import (
    ClaimNotFoundError,
    VerificationFailedError,
    verify_claim,
)


# ------------------------------------------------------------------
# Shared fixtures / fakes
# ------------------------------------------------------------------


def _make_processed_evidence(
    title: str = "Study A",
    stance: EvidenceStance = EvidenceStance.SUPPORTING,
    credibility_score: float = 0.8,
    relevance_score: float = 0.75,
    confidence: float = 0.78,
    source_type: EvidenceSourceType = EvidenceSourceType.CROSSREF,
    doi: str | None = "10.1000/a",
    metadata: dict | None = None,
) -> ProcessedEvidence:
    """Build a ProcessedEvidence item for use across verification
    tests.
    """
    return ProcessedEvidence(
        title=title,
        summary="A detailed summary describing the study's findings on the topic.",
        url="https://example.com/study",
        doi=doi,
        source_type=source_type,
        stance=stance,
        credibility_score=credibility_score,
        relevance_score=relevance_score,
        confidence=confidence,
        metadata=metadata or {"authors": ["Jane Smith"], "published_at": "2023-01-01"},
    )


def _make_evidence_package(
    supporting: list[ProcessedEvidence] | None = None,
    contradicting: list[ProcessedEvidence] | None = None,
    neutral: list[ProcessedEvidence] | None = None,
    claim_text: str = "The Earth is warming due to human activity.",
) -> EvidencePackage:
    """Build an EvidencePackage for pipeline-level tests."""
    supporting = supporting if supporting is not None else [_make_processed_evidence()]
    return EvidencePackage(
        claim_id="claim-1",
        claim_text=claim_text,
        supporting_evidence=supporting,
        contradicting_evidence=contradicting or [],
        neutral_evidence=neutral or [],
        citations={},
        total_sources_retrieved=len(supporting) + len(contradicting or []) + len(neutral or []),
        total_sources_retained=len(supporting) + len(contradicting or []) + len(neutral or []),
        processing_time_seconds=0.1,
    )


def _mock_embedding_model(vector_map: dict[str, list[float]] | None = None) -> MagicMock:
    """Build a mock SentenceTransformer that returns deterministic
    embeddings for encode() calls.
    """
    model = MagicMock()

    def _encode(texts, convert_to_numpy=True, **kwargs):
        if isinstance(texts, str):
            return np.array([1.0, 0.0, 0.0])
        return np.array([[1.0, 0.0, 0.0] for _ in texts])

    model.encode.side_effect = _encode
    return model


# ------------------------------------------------------------------
# Evidence validation
# ------------------------------------------------------------------


class TestEvidenceValidation:
    """Tests for evidence quality assessment and duplicate detection."""

    def test_assess_evidence_quality_combines_signals(self) -> None:
        """Quality score should combine credibility, relevance, and
        completeness.
        """
        item = _make_processed_evidence(credibility_score=0.9, relevance_score=0.8)
        assessment = assess_evidence_quality(item)

        assert 0.0 <= assessment.quality_score <= 1.0
        assert assessment.is_acceptable is True

    def test_assess_evidence_quality_incomplete_metadata_lowers_score(self) -> None:
        """Missing metadata should reduce the completeness component of
        the quality score.
        """
        complete_item = _make_processed_evidence()
        incomplete_item = _make_processed_evidence(metadata={})

        complete_assessment = assess_evidence_quality(complete_item)
        incomplete_assessment = assess_evidence_quality(incomplete_item)

        assert incomplete_assessment.completeness_score < complete_assessment.completeness_score

    def test_detect_duplicate_evidence_by_doi(self) -> None:
        """Items sharing a DOI should be flagged as duplicates."""
        item_a = _make_processed_evidence(title="Study A", doi="10.1000/same")
        item_b = _make_processed_evidence(title="Study A Copy", doi="10.1000/same")

        unique, duplicates = detect_duplicate_evidence([item_a, item_b])

        assert len(unique) == 1
        assert len(duplicates) == 1

    def test_validate_evidence_package_raises_on_empty(self) -> None:
        """Validating a package with no evidence should raise
        VerifierError.
        """
        package = _make_evidence_package(supporting=[], contradicting=[], neutral=[])

        import asyncio

        with pytest.raises(VerifierError):
            asyncio.run(validate_evidence_package(package))

    @pytest.mark.asyncio
    async def test_validate_evidence_package_success(self) -> None:
        """A well-formed package should validate successfully and
        return accepted evidence.
        """
        package = _make_evidence_package()
        mock_model = _mock_embedding_model()

        with patch("engines.verification.verifier.get_embedding_model", return_value=mock_model):
            result = await validate_evidence_package(package)

        assert isinstance(result, VerificationResult)
        assert result.metrics.total_evidence_count >= 1


# ------------------------------------------------------------------
# Source credibility evaluation
# ------------------------------------------------------------------


class TestSourceCredibility:
    """Tests for aggregate source credibility evaluation."""

    def test_evaluate_source_credibility_empty_list(self) -> None:
        """Evaluating an empty evidence list should return zeroed
        defaults without raising.
        """
        result = evaluate_source_credibility([])

        assert result["average_credibility"] == 0.0
        assert result["high_credibility_ratio"] == 0.0

    def test_evaluate_source_credibility_computes_averages(self) -> None:
        """Credibility evaluation should compute correct averages and
        high-credibility ratios.
        """
        items = [
            _make_processed_evidence(credibility_score=0.9),
            _make_processed_evidence(credibility_score=0.3),
        ]

        result = evaluate_source_credibility(items)

        assert result["average_credibility"] == 0.6
        assert result["high_credibility_ratio"] == 0.5


# ------------------------------------------------------------------
# Consistency analysis & contradiction detection
# ------------------------------------------------------------------


class TestConsistencyAndContradiction:
    """Tests for cross-source consistency analysis and contradiction
    detection.
    """

    def test_classify_consensus_level_strong(self) -> None:
        """No contradictions and high agreement should classify as
        strong consensus.
        """
        level = _classify_consensus_level(agreement_score=0.9, supporting_count=3, contradicting_count=0)
        assert level == ConsensusLevel.STRONG_CONSENSUS

    def test_classify_consensus_level_insufficient(self) -> None:
        """No supporting or contradicting evidence should classify as
        insufficient evidence.
        """
        level = _classify_consensus_level(agreement_score=0.0, supporting_count=0, contradicting_count=0)
        assert level == ConsensusLevel.INSUFFICIENT_EVIDENCE

    def test_classify_consensus_level_conflicting(self) -> None:
        """A high ratio of contradicting evidence should classify as
        conflicting.
        """
        level = _classify_consensus_level(agreement_score=0.5, supporting_count=2, contradicting_count=3)
        assert level == ConsensusLevel.CONFLICTING

    def test_analyze_cross_source_consistency_detects_contradiction(self) -> None:
        """Highly similar supporting and contradicting items should be
        flagged as a contradiction pair.
        """
        supporting = [_make_processed_evidence(title="Study A", stance=EvidenceStance.SUPPORTING)]
        contradicting = [_make_processed_evidence(title="Study B", stance=EvidenceStance.CONTRADICTING)]

        mock_model = _mock_embedding_model()

        with patch("engines.verification.verifier.get_embedding_model", return_value=mock_model):
            result = analyze_cross_source_consistency(supporting + contradicting)

        assert result.supporting_count == 1
        assert result.contradicting_count == 1
        assert len(result.contradictions) == 1
        assert result.contradictions[0].item_a_title == "Study A"

    def test_analyze_cross_source_consistency_no_evidence(self) -> None:
        """Analyzing an empty list should return zero counts without
        error.
        """
        result = analyze_cross_source_consistency([])

        assert result.supporting_count == 0
        assert result.contradicting_count == 0
        assert result.consensus_level == ConsensusLevel.INSUFFICIENT_EVIDENCE


# ------------------------------------------------------------------
# Explainable reasoning & confidence estimation
# ------------------------------------------------------------------


class TestReasoningAndConfidence:
    """Tests for explainable reasoning, gap detection, and confidence
    estimation.
    """

    def _make_verification_result(
        self, supporting_count: int = 2, contradicting_count: int = 0, credibility: float = 0.8
    ) -> VerificationResult:
        """Build a VerificationResult for reasoning-layer tests."""
        from engines.verification.verifier import (
            ConsistencyAnalysisResult,
            EvidenceQualityAssessment,
            VerificationMetrics,
        )

        supporting_items = [
            _make_processed_evidence(title=f"Support {i}", stance=EvidenceStance.SUPPORTING)
            for i in range(supporting_count)
        ]
        contradicting_items = [
            _make_processed_evidence(title=f"Contra {i}", stance=EvidenceStance.CONTRADICTING)
            for i in range(contradicting_count)
        ]
        accepted = supporting_items + contradicting_items

        assessments = [
            EvidenceQualityAssessment(
                title=item.title,
                quality_score=0.7,
                credibility_score=item.credibility_score,
                relevance_score=item.relevance_score,
                completeness_score=1.0,
                is_acceptable=True,
            )
            for item in accepted
        ]

        consistency = ConsistencyAnalysisResult(
            agreement_score=0.8,
            consensus_level=ConsensusLevel.STRONG_CONSENSUS
            if contradicting_count == 0
            else ConsensusLevel.MIXED,
            contradictions=[],
            supporting_count=supporting_count,
            contradicting_count=contradicting_count,
            neutral_count=0,
        )

        metrics = VerificationMetrics(
            total_evidence_count=len(accepted),
            average_credibility=credibility,
            average_relevance=0.75,
            average_quality=0.7,
            high_credibility_ratio=1.0 if credibility >= 0.75 else 0.0,
            source_diversity=1,
        )

        return VerificationResult(
            claim_text="The Earth is warming due to human activity.",
            accepted_evidence=accepted,
            rejected_evidence=[],
            quality_assessments=assessments,
            consistency=consistency,
            metrics=metrics,
        )

    def test_detect_information_gaps_flags_insufficient_evidence(self) -> None:
        """Fewer than 3 evidence items should trigger an insufficient
        evidence gap.
        """
        result = self._make_verification_result(supporting_count=1)
        gaps = detect_information_gaps(result)

        gap_types = {gap.gap_type for gap in gaps}
        assert GapType.INSUFFICIENT_EVIDENCE in gap_types

    def test_detect_information_gaps_no_evidence(self) -> None:
        """A result with zero evidence should flag NO_EVIDENCE and
        nothing else.
        """
        result = self._make_verification_result(supporting_count=0, contradicting_count=0)
        gaps = detect_information_gaps(result)

        assert len(gaps) == 1
        assert gaps[0].gap_type == GapType.NO_EVIDENCE

    def test_estimate_uncertainty_zero_evidence_is_maximal(self) -> None:
        """Zero evidence should yield maximal uncertainty."""
        result = self._make_verification_result(supporting_count=0, contradicting_count=0)
        gaps = detect_information_gaps(result)

        uncertainty = estimate_uncertainty(result, gaps)
        assert uncertainty == 1.0

    def test_estimate_confidence_higher_for_stronger_evidence(self) -> None:
        """A larger, higher-credibility, single-sided evidence set
        should yield higher confidence than a weaker one.
        """
        strong_result = self._make_verification_result(supporting_count=5, credibility=0.9)
        weak_result = self._make_verification_result(supporting_count=1, credibility=0.3)

        strong_gaps = detect_information_gaps(strong_result)
        weak_gaps = detect_information_gaps(weak_result)

        strong_confidence = estimate_confidence(strong_result, strong_gaps)
        weak_confidence = estimate_confidence(weak_result, weak_gaps)

        assert strong_confidence.score > weak_confidence.score

    def test_estimate_confidence_zero_evidence(self) -> None:
        """Zero evidence should produce the lowest confidence level."""
        result = self._make_verification_result(supporting_count=0, contradicting_count=0)
        gaps = detect_information_gaps(result)

        confidence = estimate_confidence(result, gaps)

        assert confidence.score == 0.0
        assert confidence.level == ConfidenceLevel.VERY_LOW

    def test_generate_reasoning_produces_full_result(self) -> None:
        """generate_reasoning should produce a complete ReasoningResult
        with a non-empty justification and reasoning chain.
        """
        result = self._make_verification_result(supporting_count=3)
        reasoning = generate_reasoning(result)

        assert isinstance(reasoning, ReasoningResult)
        assert reasoning.justification
        assert len(reasoning.reasoning_chain) >= 4
        assert reasoning.confidence.score >= 0.0


# ------------------------------------------------------------------
# Verification report generation
# ------------------------------------------------------------------


class TestReportGeneration:
    """Tests for verdict determination and report assembly."""

    def _build_result_and_reasoning(
        self, supporting_count: int = 3, contradicting_count: int = 0
    ) -> tuple[VerificationResult, ReasoningResult]:
        """Build a matched VerificationResult/ReasoningResult pair."""
        helper = TestReasoningAndConfidence()
        result = helper._make_verification_result(
            supporting_count=supporting_count, contradicting_count=contradicting_count
        )
        reasoning = generate_reasoning(result)
        return result, reasoning

    def test_determine_verdict_true_for_strong_support(self) -> None:
        """Strong consensus with only supporting evidence should yield
        a TRUE verdict.
        """
        result, reasoning = self._build_result_and_reasoning(supporting_count=4, contradicting_count=0)
        verdict = determine_verdict(result, reasoning)

        assert verdict == VerificationVerdict.TRUE

    def test_determine_verdict_unverified_for_no_evidence(self) -> None:
        """No evidence should always yield an UNVERIFIED verdict."""
        helper = TestReasoningAndConfidence()
        result = helper._make_verification_result(supporting_count=0, contradicting_count=0)
        reasoning = generate_reasoning(result)

        verdict = determine_verdict(result, reasoning)
        assert verdict == VerificationVerdict.UNVERIFIED

    def test_generate_verification_report_structure(self) -> None:
        """generate_verification_report should produce a report with
        all required sections populated.
        """
        result, reasoning = self._build_result_and_reasoning(supporting_count=3)

        with patch("engines.verification.reports.generate_reference_list", return_value=[]):
            report = generate_verification_report(result, reasoning)

        assert report.verdict in VerificationVerdict
        assert report.executive_summary
        assert report.confidence.confidence_score == reasoning.confidence.score
        assert isinstance(report.supporting_evidence, list)
        assert report.quality_summary.total_evidence_count == result.metrics.total_evidence_count


# ------------------------------------------------------------------
# Pipeline execution
# ------------------------------------------------------------------


class TestPipelineExecution:
    """Tests for the full verification pipeline orchestration."""

    @pytest.mark.asyncio
    async def test_run_verification_pipeline_success(self) -> None:
        """A successful run should return a populated
        VerificationPackage with all stages completed.
        """
        package = _make_evidence_package()
        mock_model = _mock_embedding_model()

        with patch("engines.verification.verifier.get_embedding_model", return_value=mock_model), patch(
            "engines.verification.reports.generate_reference_list", return_value=[]
        ):
            verification_package = await run_verification_pipeline(package)

        assert isinstance(verification_package, VerificationPackage)
        assert verification_package.claim_text == package.claim_text
        assert VerificationPipelineStage.REPORT_GENERATION in verification_package.completed_stages

    @pytest.mark.asyncio
    async def test_run_verification_pipeline_validation_failure_raises(self) -> None:
        """A validation failure (empty evidence) should raise
        VerificationPipelineError tagged with the VALIDATION stage.
        """
        empty_package = _make_evidence_package(supporting=[], contradicting=[], neutral=[])

        with pytest.raises(VerificationPipelineError) as exc_info:
            await run_verification_pipeline(empty_package)

        assert exc_info.value.stage == VerificationPipelineStage.VALIDATION

    @pytest.mark.asyncio
    async def test_run_verification_pipeline_reasoning_failure_raises(self) -> None:
        """A reasoning-stage failure should raise
        VerificationPipelineError tagged with the REASONING stage.
        """
        package = _make_evidence_package()
        mock_model = _mock_embedding_model()

        with patch("engines.verification.verifier.get_embedding_model", return_value=mock_model), patch(
            "engines.verification.pipeline.generate_reasoning_async",
            new=AsyncMock(side_effect=RuntimeError("reasoning failed")),
        ):
            with pytest.raises(VerificationPipelineError) as exc_info:
                await run_verification_pipeline(package)

        assert exc_info.value.stage == VerificationPipelineStage.REASONING


# ------------------------------------------------------------------
# Verification service
# ------------------------------------------------------------------


class FakeAsyncSession:
    """A minimal fake AsyncSession supporting the operations used by
    verification_service, for isolated unit testing.
    """

    def __init__(self, claim: object | None = None, existing_report: object | None = None) -> None:
        """Initialize the fake session with optional preset claim and
        report state.
        """
        self._claim = claim
        self._existing_report = existing_report
        self.added: list[object] = []
        self.committed = False

    def add(self, obj: object) -> None:
        """Record an object as added to the session."""
        self.added.append(obj)

    async def flush(self) -> None:
        """Simulate assigning a primary key on flush."""
        for obj in self.added:
            if getattr(obj, "id", None) is None:
                obj.id = uuid.uuid4()

    async def commit(self) -> None:
        """Mark the session as committed."""
        self.committed = True

    async def refresh(self, obj: object) -> None:
        """No-op refresh for the fake session."""
        return None

    async def execute(self, *_args: object, **_kwargs: object) -> MagicMock:
        """Simulate query execution, returning canned scalar results
        based on internal state.
        """
        mock_result = MagicMock()
        if self._existing_report is not None:
            mock_result.scalar_one_or_none.return_value = self._existing_report
        else:
            mock_result.scalar_one_or_none.return_value = None
        mock_result.scalars.return_value.all.return_value = []
        return mock_result

    async def __aenter__(self) -> "FakeAsyncSession":
        """Support use as an async context manager."""
        return self

    async def __aexit__(self, *args: object) -> None:
        """Support use as an async context manager."""
        return None


class TestVerificationService:
    """Tests for the verification service layer, with the database and
    pipelines mocked.
    """

    @pytest.mark.asyncio
    async def test_verify_claim_not_found_raises(self) -> None:
        """Verifying a claim that doesn't resolve to an owned claim
        should raise ClaimNotFoundError.
        """
        fake_session = FakeAsyncSession()

        with patch(
            "services.verification_service.async_session_factory", return_value=fake_session
        ):
            payload = VerificationRequest(claim_id=uuid.uuid4(), force_reverify=False)
            with pytest.raises(ClaimNotFoundError):
                await verify_claim(payload, user_id=uuid.uuid4())

    @pytest.mark.asyncio
    async def test_verify_claim_pipeline_failure_raises(self) -> None:
        """A failure in the underlying pipelines should surface as
        VerificationFailedError.
        """
        from database.models import ExtractedClaim

        claim = ExtractedClaim(
            id=uuid.uuid4(),
            project_id=uuid.uuid4(),
            source_id=uuid.uuid4(),
            claim_text="Some claim.",
        )

        fake_session = FakeAsyncSession()

        with patch(
            "services.verification_service.async_session_factory", return_value=fake_session
        ), patch(
            "services.verification_service._get_owned_claim", new=AsyncMock(return_value=claim)
        ), patch(
            "services.verification_service.run_evidence_pipeline",
            new=AsyncMock(side_effect=RuntimeError("evidence retrieval failed")),
        ):
            payload = VerificationRequest(claim_id=claim.id, force_reverify=True)
            with pytest.raises(VerificationFailedError):
                await verify_claim(payload, user_id=uuid.uuid4())

    @pytest.mark.asyncio
    async def test_verify_claim_returns_existing_report_without_force(self) -> None:
        """When force_reverify is False and a report already exists,
        the existing report should be returned without re-running the
        pipeline.
        """
        from database.models import ExtractedClaim, VerificationReport

        claim_id = uuid.uuid4()
        claim = ExtractedClaim(
            id=claim_id, project_id=uuid.uuid4(), source_id=uuid.uuid4(), claim_text="Some claim."
        )
        from datetime import datetime, timezone

        now = datetime.now(timezone.utc)
        existing_report = VerificationReport(
            id=uuid.uuid4(),
            project_id=claim.project_id,
            claim_id=claim_id,
            verdict=VerificationVerdict.TRUE,
            confidence_score=0.9,
            evidence_count=3,
            is_finalized=True,
            created_at=now,
            updated_at=now,
        )

        fake_session = FakeAsyncSession(existing_report=existing_report)

        with patch(
            "services.verification_service.async_session_factory", return_value=fake_session
        ), patch(
            "services.verification_service._get_owned_claim", new=AsyncMock(return_value=claim)
        ), patch(
            "services.verification_service.run_evidence_pipeline"
        ) as mock_evidence_pipeline:
            payload = VerificationRequest(claim_id=claim_id, force_reverify=False)
            response = await verify_claim(payload, user_id=uuid.uuid4())

        mock_evidence_pipeline.assert_not_called()
        assert response.verdict == VerificationVerdict.TRUE