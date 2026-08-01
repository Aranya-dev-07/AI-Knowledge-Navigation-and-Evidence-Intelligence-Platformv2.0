"""Verification service layer.

Implements the business logic for claim verification: executing the
Verification Engine pipeline (evidence retrieval, validation,
reasoning, and report generation), persisting results, managing
verification history, retrieving/exporting reports, and coordinating
all related database operations. Contains no FastAPI routes.
"""

import csv
import io
import json
from dataclasses import dataclass
from typing import Any
from uuid import UUID

import fitz  # PyMuPDF
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from core.system import get_logger
from database.database import async_session_factory
from database.models import (
    ClaimStatus,
    Evidence,
    EvidenceStance as ORMEvidenceStance,
    ExtractedClaim,
    ResearchProject,
    VerificationReport,
    VerificationVerdict,
)
from database.schemas import (
    BatchVerificationRequest,
    BatchVerificationResponse,
    ReportExportRequest,
    VerificationHistoryResponse,
    VerificationReportResponse,
    VerificationRequest,
    VerificationResponse,
)
from engines.evidence.citations import CitationStyle
from engines.evidence.pipeline import run_evidence_pipeline
from engines.evidence.processing import EvidenceStance as EngineEvidenceStance, ProcessedEvidence
from engines.verification.pipeline import (
    VerificationPackage,
    VerificationPipelineError,
    run_verification_pipeline,
)
from utils.constants import MAX_BATCH_VERIFICATION_SIZE

logger = get_logger("trustlens.engine")


# ----------------------------------------------------------------------
# Service-level exceptions
# ----------------------------------------------------------------------


class ClaimNotFoundError(Exception):
    """Raised when a claim cannot be located for the requesting user."""


class VerificationFailedError(Exception):
    """Raised when the verification pipeline fails to process a claim."""


class EmptyBatchError(Exception):
    """Raised when a batch verification request contains no claims."""


class BatchSizeExceededError(Exception):
    """Raised when a batch verification request exceeds the maximum
    allowed size.
    """


class ReportNotFoundError(Exception):
    """Raised when a verification report cannot be located for the
    requesting user.
    """


class UnsupportedExportFormatError(Exception):
    """Raised when a requested report export format is not supported."""


# ----------------------------------------------------------------------
# Export payload container
# ----------------------------------------------------------------------


@dataclass
class ExportedReport:
    """The raw output of a report export operation.

    Attributes:
        content: The exported report's raw byte content.
        media_type: The MIME type of the exported content.
        filename: A suggested filename for the downloaded export.
    """

    content: bytes
    media_type: str
    filename: str


# ----------------------------------------------------------------------
# Internal helpers
# ----------------------------------------------------------------------

_ORM_STANCE_MAP: dict[EngineEvidenceStance, ORMEvidenceStance] = {
    EngineEvidenceStance.SUPPORTING: ORMEvidenceStance.SUPPORTING,
    EngineEvidenceStance.CONTRADICTING: ORMEvidenceStance.CONTRADICTING,
    EngineEvidenceStance.NEUTRAL: ORMEvidenceStance.NEUTRAL,
}


def _report_to_response(report: VerificationReport) -> VerificationResponse:
    """Convert a ``VerificationReport`` ORM instance into its response
    schema.

    Args:
        report: The ORM instance to convert.

    Returns:
        VerificationResponse: The serialized verification response.
    """
    return VerificationResponse.model_validate(report)


async def _get_owned_claim(
    session: AsyncSession, claim_id: UUID, user_id: UUID
) -> ExtractedClaim:
    """Fetch a claim, ensuring its parent research project belongs to
    the given user.

    Args:
        session: The active database session.
        claim_id: Unique identifier of the claim.
        user_id: Unique identifier of the requesting user.

    Returns:
        ExtractedClaim: The matching claim.

    Raises:
        ClaimNotFoundError: If no matching claim exists for this user.
    """
    result = await session.execute(
        select(ExtractedClaim)
        .join(ResearchProject, ExtractedClaim.project_id == ResearchProject.id)
        .where(ExtractedClaim.id == claim_id, ResearchProject.owner_id == user_id)
    )
    claim = result.scalar_one_or_none()

    if claim is None:
        raise ClaimNotFoundError(f"Claim {claim_id} not found for this user")

    return claim


async def _get_owned_report(
    session: AsyncSession, report_id: UUID, user_id: UUID
) -> VerificationReport:
    """Fetch a verification report, ensuring its parent research
    project belongs to the given user.

    Args:
        session: The active database session.
        report_id: Unique identifier of the verification report.
        user_id: Unique identifier of the requesting user.

    Returns:
        VerificationReport: The matching verification report.

    Raises:
        ReportNotFoundError: If no matching report exists for this
            user.
    """
    result = await session.execute(
        select(VerificationReport)
        .join(ResearchProject, VerificationReport.project_id == ResearchProject.id)
        .where(VerificationReport.id == report_id, ResearchProject.owner_id == user_id)
    )
    report = result.scalar_one_or_none()

    if report is None:
        raise ReportNotFoundError(f"Verification report {report_id} not found for this user")

    return report


def _resolve_claim_status(verdict: VerificationVerdict) -> ClaimStatus:
    """Map a verification verdict to the claim's persisted status.

    Args:
        verdict: The determined verification verdict.

    Returns:
        ClaimStatus: The corresponding claim status.
    """
    if verdict == VerificationVerdict.MISLEADING:
        return ClaimStatus.DISPUTED
    if verdict == VerificationVerdict.UNVERIFIED:
        return ClaimStatus.UNVERIFIED
    return ClaimStatus.VERIFIED


async def _persist_verification_package(
    session: AsyncSession, claim: ExtractedClaim, package: VerificationPackage
) -> VerificationReport:
    """Persist the results of a verification pipeline run for a claim.

    Args:
        session: The active database session.
        claim: The claim that was verified.
        package: The completed verification package.

    Returns:
        VerificationReport: The newly persisted verification report
            row.
    """
    accepted_items: list[ProcessedEvidence] = package.verification_result.accepted_evidence

    report = VerificationReport(
        project_id=claim.project_id,
        claim_id=claim.id,
        verdict=package.report.verdict,
        confidence_score=package.reasoning_result.confidence.score,
        reasoning_summary=package.reasoning_result.justification,
        evidence_count=len(accepted_items),
        is_finalized=True,
    )
    session.add(report)
    await session.flush()

    for item in accepted_items:
        session.add(
            Evidence(
                claim_id=claim.id,
                source_name=item.title,
                source_url=item.url,
                citation=None,
                excerpt=item.summary,
                stance=_ORM_STANCE_MAP.get(item.stance, ORMEvidenceStance.NEUTRAL),
                credibility_score=item.credibility_score,
                relevance_score=item.relevance_score,
            )
        )

    claim.status = _resolve_claim_status(package.report.verdict)
    claim.confidence_score = package.reasoning_result.confidence.score

    await session.flush()
    return report


async def _execute_verification_for_claim(
    session: AsyncSession, claim: ExtractedClaim
) -> VerificationReport:
    """Run the full verification pipeline for a single claim and
    persist the results.

    Args:
        session: The active database session.
        claim: The claim to verify.

    Returns:
        VerificationReport: The newly persisted verification report.

    Raises:
        VerificationFailedError: If the verification pipeline fails.
    """
    try:
        evidence_package = await run_evidence_pipeline(
            claim.claim_text, claim_id=str(claim.id)
        )
        verification_package = await run_verification_pipeline(
            evidence_package, claim_id=str(claim.id)
        )
    except VerificationPipelineError as exc:
        raise VerificationFailedError(
            f"Verification failed for claim {claim.id}: {exc.message}"
        ) from exc
    except Exception as exc:
        raise VerificationFailedError(
            f"Unexpected error verifying claim {claim.id}: {exc}"
        ) from exc

    return await _persist_verification_package(session, claim, verification_package)


# ----------------------------------------------------------------------
# Verify a single claim
# ----------------------------------------------------------------------


async def verify_claim(payload: VerificationRequest, user_id: UUID) -> VerificationResponse:
    """Verify a single extracted claim, running the full verification
    pipeline and persisting the resulting report.

    Args:
        payload: The verification request, identifying the claim and
            whether to force re-verification.
        user_id: Unique identifier of the requesting user.

    Returns:
        VerificationResponse: The resulting (or existing) verification
            report.

    Raises:
        ClaimNotFoundError: If the claim does not exist or does not
            belong to the user.
        VerificationFailedError: If the verification pipeline fails.
    """
    async with async_session_factory() as session:
        claim = await _get_owned_claim(session, payload.claim_id, user_id)

        if not payload.force_reverify:
            existing = await session.execute(
                select(VerificationReport)
                .where(VerificationReport.claim_id == claim.id)
                .order_by(VerificationReport.created_at.desc())
                .limit(1)
            )
            existing_report = existing.scalar_one_or_none()
            if existing_report is not None:
                return _report_to_response(existing_report)

        report = await _execute_verification_for_claim(session, claim)

        await session.commit()
        await session.refresh(report)

        logger.info(
            "Verified claim | claim_id=%s | report_id=%s | verdict=%s",
            claim.id,
            report.id,
            report.verdict,
        )
        return _report_to_response(report)


# ----------------------------------------------------------------------
# Batch verification
# ----------------------------------------------------------------------


async def verify_claims_batch(
    payload: BatchVerificationRequest, user_id: UUID
) -> BatchVerificationResponse:
    """Verify multiple extracted claims in a single batch operation.

    Args:
        payload: The batch verification request, containing claim IDs
            and whether to force re-verification.
        user_id: Unique identifier of the requesting user.

    Returns:
        BatchVerificationResponse: Per-claim verification outcomes and
            an aggregate summary.

    Raises:
        EmptyBatchError: If the batch contains no claim IDs.
        BatchSizeExceededError: If the batch exceeds the maximum
            allowed size.
    """
    if not payload.claim_ids:
        raise EmptyBatchError("Batch verification request must include at least one claim")

    if len(payload.claim_ids) > MAX_BATCH_VERIFICATION_SIZE:
        raise BatchSizeExceededError(
            f"Batch size exceeds the maximum allowed size of {MAX_BATCH_VERIFICATION_SIZE}"
        )

    results: list[VerificationResponse] = []
    total_failed = 0

    for claim_id in payload.claim_ids:
        try:
            response = await verify_claim(
                VerificationRequest(claim_id=claim_id, force_reverify=payload.force_reverify),
                user_id=user_id,
            )
            results.append(response)
        except (ClaimNotFoundError, VerificationFailedError) as exc:
            total_failed += 1
            logger.error("Batch verification failed for claim | claim_id=%s | error=%s", claim_id, exc)

    return BatchVerificationResponse(
        results=results,
        total_processed=len(results),
        total_failed=total_failed,
    )


# ----------------------------------------------------------------------
# Retrieve verification reports
# ----------------------------------------------------------------------


async def get_report(report_id: UUID, user_id: UUID) -> VerificationReportResponse:
    """Retrieve a verification report by its identifier.

    Args:
        report_id: Unique identifier of the verification report.
        user_id: Unique identifier of the requesting user.

    Returns:
        VerificationReportResponse: The full verification report.

    Raises:
        ReportNotFoundError: If the report does not exist or does not
            belong to the user.
    """
    async with async_session_factory() as session:
        report = await _get_owned_report(session, report_id, user_id)

        evidence_result = await session.execute(
            select(Evidence).where(Evidence.claim_id == report.claim_id)
        )
        evidence_rows = evidence_result.scalars().all()

        return VerificationReportResponse(
            id=report.id,
            project_id=report.project_id,
            claim_id=report.claim_id,
            verdict=report.verdict,
            confidence_score=report.confidence_score,
            reasoning_summary=report.reasoning_summary,
            evidence_count=report.evidence_count,
            is_finalized=report.is_finalized,
            evidence=list(evidence_rows),
            created_at=report.created_at,
            updated_at=report.updated_at,
        )


async def get_report_details(report_id: UUID, user_id: UUID) -> VerificationReportResponse:
    """Retrieve an in-depth breakdown of a verification report,
    including its full supporting evidence.

    Args:
        report_id: Unique identifier of the verification report.
        user_id: Unique identifier of the requesting user.

    Returns:
        VerificationReportResponse: The detailed verification report.

    Raises:
        ReportNotFoundError: If the report does not exist or does not
            belong to the user.
    """
    return await get_report(report_id, user_id)


# ----------------------------------------------------------------------
# Export verification reports
# ----------------------------------------------------------------------


async def export_report(
    report_id: UUID, payload: ReportExportRequest, user_id: UUID
) -> ExportedReport:
    """Export a verification report as a downloadable file.

    Args:
        report_id: Unique identifier of the verification report.
        payload: The export request, specifying the target format.
        user_id: Unique identifier of the requesting user.

    Returns:
        ExportedReport: The exported report's raw content, media type,
            and suggested filename.

    Raises:
        ReportNotFoundError: If the report does not exist or does not
            belong to the user.
        UnsupportedExportFormatError: If the requested export format is
            not supported.
    """
    report_response = await get_report_details(report_id, user_id)

    if payload.format == "json":
        return _export_as_json(report_response)
    if payload.format == "csv":
        return _export_as_csv(report_response)
    if payload.format == "pdf":
        return _export_as_pdf(report_response)

    raise UnsupportedExportFormatError(f"Unsupported export format: {payload.format}")


def _export_as_json(report: VerificationReportResponse) -> ExportedReport:
    """Export a verification report as a JSON file.

    Args:
        report: The verification report to export.

    Returns:
        ExportedReport: The JSON-encoded report content.
    """
    payload = report.model_dump(mode="json")
    content = json.dumps(payload, indent=2).encode("utf-8")

    return ExportedReport(
        content=content,
        media_type="application/json",
        filename=f"verification_report_{report.id}.json",
    )


def _export_as_csv(report: VerificationReportResponse) -> ExportedReport:
    """Export a verification report's evidence as a CSV file.

    Args:
        report: The verification report to export.

    Returns:
        ExportedReport: The CSV-encoded report content.
    """
    buffer = io.StringIO()
    writer = csv.writer(buffer)

    writer.writerow(["Report ID", str(report.id)])
    writer.writerow(["Verdict", report.verdict.value if hasattr(report.verdict, "value") else report.verdict])
    writer.writerow(["Confidence Score", report.confidence_score])
    writer.writerow([])
    writer.writerow(["Source", "Stance", "Credibility", "Relevance", "URL"])

    for item in report.evidence:
        writer.writerow(
            [
                item.source_name,
                item.stance.value if hasattr(item.stance, "value") else item.stance,
                item.credibility_score,
                item.relevance_score,
                item.source_url or "",
            ]
        )

    content = buffer.getvalue().encode("utf-8")

    return ExportedReport(
        content=content,
        media_type="text/csv",
        filename=f"verification_report_{report.id}.csv",
    )


def _export_as_pdf(report: VerificationReportResponse) -> ExportedReport:
    """Export a verification report as a simple PDF document.

    Args:
        report: The verification report to export.

    Returns:
        ExportedReport: The PDF-encoded report content.
    """
    verdict_label = report.verdict.value if hasattr(report.verdict, "value") else str(report.verdict)

    lines = [
        "TrustLens AI - Verification Report",
        f"Report ID: {report.id}",
        f"Verdict: {verdict_label}",
        f"Confidence Score: {report.confidence_score}",
        f"Evidence Count: {report.evidence_count}",
        "",
        "Reasoning Summary:",
        report.reasoning_summary or "N/A",
        "",
        "Evidence:",
    ]
    for item in report.evidence:
        stance_label = item.stance.value if hasattr(item.stance, "value") else str(item.stance)
        lines.append(f"- [{stance_label}] {item.source_name} (credibility: {item.credibility_score})")

    document = fitz.open()
    page = document.new_page()
    text_box = fitz.Rect(36, 36, page.rect.width - 36, page.rect.height - 36)
    page.insert_textbox(text_box, "\n".join(lines), fontsize=10, fontname="helv")

    content = document.tobytes()
    document.close()

    return ExportedReport(
        content=content,
        media_type="application/pdf",
        filename=f"verification_report_{report.id}.pdf",
    )


# ----------------------------------------------------------------------
# Retrieve verification history
# ----------------------------------------------------------------------


async def get_user_verification_history(
    user_id: UUID, limit: int = 20, offset: int = 0
) -> list[VerificationHistoryResponse]:
    """Retrieve a paginated list of a user's past verification reports.

    Args:
        user_id: Unique identifier of the requesting user.
        limit: Maximum number of records to return.
        offset: Number of records to skip, for pagination.

    Returns:
        list[VerificationHistoryResponse]: A page of past verification
            reports, ordered by most recently created first.
    """
    async with async_session_factory() as session:
        result = await session.execute(
            select(VerificationReport)
            .join(ResearchProject, VerificationReport.project_id == ResearchProject.id)
            .where(ResearchProject.owner_id == user_id)
            .order_by(VerificationReport.created_at.desc())
            .limit(limit)
            .offset(offset)
        )
        reports = result.scalars().all()

        return [VerificationHistoryResponse.model_validate(report) for report in reports]


# ----------------------------------------------------------------------
# Delete verification records
# ----------------------------------------------------------------------


async def delete_verification_report(report_id: UUID, user_id: UUID) -> None:
    """Delete a verification report and its associated evidence
    records.

    Args:
        report_id: Unique identifier of the verification report to
            delete.
        user_id: Unique identifier of the requesting user.

    Raises:
        ReportNotFoundError: If the report does not exist or does not
            belong to the user.
    """
    async with async_session_factory() as session:
        report = await _get_owned_report(session, report_id, user_id)

        evidence_result = await session.execute(
            select(Evidence).where(Evidence.claim_id == report.claim_id)
        )
        for evidence_row in evidence_result.scalars().all():
            await session.delete(evidence_row)

        await session.delete(report)
        await session.commit()

        logger.info("Deleted verification report | report_id=%s | user_id=%s", report_id, user_id)