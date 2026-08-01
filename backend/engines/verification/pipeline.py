"""Verification Engine orchestration pipeline.

Coordinates the full verification workflow — evidence validation,
explainable reasoning, and report generation — into a single async
entry point, producing the final verification package. Contains no
API endpoints; intended to be invoked from the service layer.
"""

import asyncio
import time
from dataclasses import dataclass, field
from enum import StrEnum
from typing import Any

from core.system import EngineProcessingError, get_logger
from engines.evidence.citations import CitationStyle
from engines.evidence.pipeline import EvidencePackage
from engines.verification.reasoning import ReasoningResult, generate_reasoning_async
from engines.verification.reports import VerificationReport, generate_verification_report
from engines.verification.verifier import (
    DEFAULT_MIN_QUALITY_SCORE,
    VerificationResult,
    VerifierError,
    validate_evidence_package,
)

logger = get_logger("trustlens.engine")


# ----------------------------------------------------------------------
# Pipeline result models
# ----------------------------------------------------------------------


class VerificationPipelineStage(StrEnum):
    """Named stages of the verification pipeline."""

    VALIDATION = "validation"
    REASONING = "reasoning"
    REPORT_GENERATION = "report_generation"


@dataclass
class VerificationPackage:
    """The final, unified output of the verification pipeline.

    Attributes:
        claim_id: Identifier of the claim this package was built for,
            if provided by the caller.
        claim_text: The factual claim that was verified.
        verification_result: The evidence validation/verification
            result.
        reasoning_result: The explainable reasoning result.
        report: The complete, export-ready verification report.
        processing_time_seconds: Wall-clock time taken to run the
            pipeline.
        completed_stages: The pipeline stages that completed
            successfully.
    """

    claim_id: str | None
    claim_text: str
    verification_result: VerificationResult
    reasoning_result: ReasoningResult
    report: VerificationReport
    processing_time_seconds: float
    completed_stages: list[VerificationPipelineStage] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        """Convert this verification package into a plain,
        JSON-serializable dictionary.

        Returns:
            dict[str, Any]: A dictionary representation of the
                verification package, with nested objects serialized as
                well.
        """
        return {
            "claim_id": self.claim_id,
            "claim_text": self.claim_text,
            "verification_result": self.verification_result.to_dict(),
            "reasoning_result": self.reasoning_result.to_dict(),
            "report": self.report.to_dict(),
            "processing_time_seconds": self.processing_time_seconds,
            "completed_stages": [stage.value for stage in self.completed_stages],
        }


class VerificationPipelineError(EngineProcessingError):
    """Raised when the verification pipeline fails to process a claim.

    Attributes:
        stage: The pipeline stage during which the failure occurred.
        claim_text: The claim being processed when the failure
            occurred.
    """

    def __init__(
        self,
        stage: VerificationPipelineStage,
        claim_text: str,
        message: str,
        details: dict[str, Any] | None = None,
    ) -> None:
        """Initialize the pipeline error.

        Args:
            stage: The pipeline stage during which the failure
                occurred.
            claim_text: The claim being processed when the failure
                occurred.
            message: A human-readable description of the failure.
            details: Optional structured context about the error.
        """
        super().__init__(message, details=details)
        self.stage = stage
        self.claim_text = claim_text


# ----------------------------------------------------------------------
# Individual stage runners
# ----------------------------------------------------------------------


async def _run_validation_stage(
    package: EvidencePackage, min_quality_score: float
) -> VerificationResult:
    """Run the evidence validation/verification stage.

    Args:
        package: The structured evidence package to validate.
        min_quality_score: Minimum quality score required for an
            evidence item to be accepted.

    Returns:
        VerificationResult: The validated verification result.

    Raises:
        VerificationPipelineError: If validation fails.
    """
    try:
        return await validate_evidence_package(package, min_quality_score=min_quality_score)
    except VerifierError as exc:
        raise VerificationPipelineError(
            stage=VerificationPipelineStage.VALIDATION,
            claim_text=package.claim_text,
            message=f"Failed to validate evidence package: {exc.message}",
            details=exc.details,
        ) from exc
    except Exception as exc:
        raise VerificationPipelineError(
            stage=VerificationPipelineStage.VALIDATION,
            claim_text=package.claim_text,
            message="Unexpected error during evidence validation",
            details={"error": str(exc)},
        ) from exc


async def _run_reasoning_stage(result: VerificationResult) -> ReasoningResult:
    """Run the explainable reasoning stage.

    Args:
        result: The validated verification result to reason about.

    Returns:
        ReasoningResult: The explainable reasoning result.

    Raises:
        VerificationPipelineError: If reasoning generation fails.
    """
    try:
        return await generate_reasoning_async(result)
    except Exception as exc:
        raise VerificationPipelineError(
            stage=VerificationPipelineStage.REASONING,
            claim_text=result.claim_text,
            message="Failed to generate explainable reasoning",
            details={"error": str(exc)},
        ) from exc


async def _run_report_stage(
    result: VerificationResult,
    reasoning: ReasoningResult,
    citation_style: CitationStyle,
) -> VerificationReport:
    """Run the verification report generation stage in a worker thread.

    Args:
        result: The validated verification result.
        reasoning: The explainable reasoning result.
        citation_style: The citation style to use for the report's
            reference list.

    Returns:
        VerificationReport: The complete, export-ready verification
            report.

    Raises:
        VerificationPipelineError: If report generation fails.
    """
    try:
        return await asyncio.to_thread(
            generate_verification_report, result, reasoning, citation_style
        )
    except Exception as exc:
        raise VerificationPipelineError(
            stage=VerificationPipelineStage.REPORT_GENERATION,
            claim_text=result.claim_text,
            message="Failed to generate verification report",
            details={"error": str(exc)},
        ) from exc


# ----------------------------------------------------------------------
# Full pipeline orchestration (single claim)
# ----------------------------------------------------------------------


async def run_verification_pipeline(
    evidence_package: EvidencePackage,
    claim_id: str | None = None,
    min_quality_score: float = DEFAULT_MIN_QUALITY_SCORE,
    citation_style: CitationStyle = CitationStyle.APA,
) -> VerificationPackage:
    """Run the complete verification pipeline for a single claim's
    evidence package.

    Executes, in order: evidence validation (quality assessment,
    duplicate removal, consistency analysis), explainable reasoning
    (synthesis, gap detection, confidence estimation), and structured
    report generation, producing a unified verification package.

    Args:
        evidence_package: The structured evidence package produced by
            the Evidence Intelligence Engine for the claim.
        claim_id: Optional identifier of the claim, carried through to
            the resulting package for traceability.
        min_quality_score: Minimum quality score required for an
            evidence item to be accepted during validation. Defaults to
            ``DEFAULT_MIN_QUALITY_SCORE``.
        citation_style: The citation style to use for the final
            report's reference list. Defaults to
            ``CitationStyle.APA``.

    Returns:
        VerificationPackage: The final, unified verification package.

    Raises:
        VerificationPipelineError: If any pipeline stage fails.
    """
    start_time = time.monotonic()
    completed_stages: list[VerificationPipelineStage] = []

    logger.info("Starting verification pipeline | claim=%.60s", evidence_package.claim_text)

    verification_result = await _run_validation_stage(evidence_package, min_quality_score)
    completed_stages.append(VerificationPipelineStage.VALIDATION)

    reasoning_result = await _run_reasoning_stage(verification_result)
    completed_stages.append(VerificationPipelineStage.REASONING)

    report = await _run_report_stage(verification_result, reasoning_result, citation_style)
    completed_stages.append(VerificationPipelineStage.REPORT_GENERATION)

    processing_time = round(time.monotonic() - start_time, 4)

    logger.info(
        "Completed verification pipeline | claim=%.60s | verdict=%s | confidence=%s | duration_s=%s",
        evidence_package.claim_text,
        report.verdict.value,
        reasoning_result.confidence.score,
        processing_time,
    )

    return VerificationPackage(
        claim_id=claim_id or evidence_package.claim_id,
        claim_text=evidence_package.claim_text,
        verification_result=verification_result,
        reasoning_result=reasoning_result,
        report=report,
        processing_time_seconds=processing_time,
        completed_stages=completed_stages,
    )


# ----------------------------------------------------------------------
# Batch orchestration (multiple claims)
# ----------------------------------------------------------------------


async def run_verification_pipeline_batch(
    evidence_packages: list[EvidencePackage],
    min_quality_score: float = DEFAULT_MIN_QUALITY_SCORE,
    citation_style: CitationStyle = CitationStyle.APA,
) -> list[VerificationPackage | VerificationPipelineError]:
    """Run the verification pipeline for multiple claims' evidence
    packages concurrently.

    Individual failures do not abort the batch; failed claims are
    represented by their raised ``VerificationPipelineError`` in the
    returned list, at the same index as the corresponding evidence
    package.

    Args:
        evidence_packages: The structured evidence packages to verify.
        min_quality_score: Minimum quality score required for an
            evidence item to be accepted, applied to every claim.
            Defaults to ``DEFAULT_MIN_QUALITY_SCORE``.
        citation_style: The citation style to use for every report.
            Defaults to ``CitationStyle.APA``.

    Returns:
        list[VerificationPackage | VerificationPipelineError]: One
            verification package (or error) per input evidence package,
            in the same order.
    """

    async def _run_single(
        package: EvidencePackage,
    ) -> VerificationPackage | VerificationPipelineError:
        """Run the pipeline for one evidence package, capturing errors
        instead of raising.

        Args:
            package: The structured evidence package to verify.

        Returns:
            VerificationPackage | VerificationPipelineError: The
                resulting verification package, or the error raised
                while building it.
        """
        try:
            return await run_verification_pipeline(
                package,
                min_quality_score=min_quality_score,
                citation_style=citation_style,
            )
        except VerificationPipelineError as exc:
            logger.error(
                "Verification pipeline failed for claim | claim=%.60s | stage=%s",
                package.claim_text,
                exc.stage,
            )
            return exc

    return await asyncio.gather(*(_run_single(package) for package in evidence_packages))