"""Verification API routes.

This module exposes endpoints for verifying extracted claims and
managing the resulting verification reports, including single and
batch verification, report retrieval, export, and history.
"""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Response, status

from api.routes.auth import get_current_user
from database.schemas import (
    BatchVerificationRequest,
    BatchVerificationResponse,
    ReportExportRequest,
    UserResponse,
    VerificationHistoryResponse,
    VerificationReportResponse,
    VerificationRequest,
    VerificationResponse,
)
from services import verification_service

router = APIRouter(prefix="/verification", tags=["Verification"])


@router.post(
    "/verify",
    response_model=VerificationResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Verify a single extracted claim",
)
async def verify_claim(
    payload: VerificationRequest,
    current_user: Annotated[UserResponse, Depends(get_current_user)],
) -> VerificationResponse:
    """Verify a single extracted claim against retrieved evidence.

    Args:
        payload: Identifies the claim to verify and any verification
            options.
        current_user: The authenticated user requesting verification.

    Returns:
        VerificationResponse: The verification outcome, including
            confidence score and reasoning summary.

    Raises:
        HTTPException: If the referenced claim does not exist or
            verification could not be completed.
    """
    try:
        return await verification_service.verify_claim(
            payload, user_id=current_user.id
        )
    except verification_service.ClaimNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Claim not found",
        ) from exc
    except verification_service.VerificationFailedError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=str(exc),
        ) from exc


@router.post(
    "/verify/batch",
    response_model=BatchVerificationResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Verify multiple extracted claims in a single request",
)
async def verify_claims_batch(
    payload: BatchVerificationRequest,
    current_user: Annotated[UserResponse, Depends(get_current_user)],
) -> BatchVerificationResponse:
    """Verify multiple extracted claims in a single batch request.

    Args:
        payload: Contains the list of claim identifiers to verify and any
            shared verification options.
        current_user: The authenticated user requesting batch
            verification.

    Returns:
        BatchVerificationResponse: Per-claim verification outcomes and an
            aggregate summary.

    Raises:
        HTTPException: If the batch is empty or exceeds the maximum
            allowed batch size.
    """
    try:
        return await verification_service.verify_claims_batch(
            payload, user_id=current_user.id
        )
    except verification_service.EmptyBatchError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        ) from exc
    except verification_service.BatchSizeExceededError as exc:
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail=str(exc),
        ) from exc


@router.get(
    "/reports/{report_id}",
    response_model=VerificationReportResponse,
    summary="Retrieve a verification report",
)
async def get_report(
    report_id: UUID,
    current_user: Annotated[UserResponse, Depends(get_current_user)],
) -> VerificationReportResponse:
    """Retrieve a verification report by its identifier.

    Args:
        report_id: Unique identifier of the verification report.
        current_user: The authenticated user requesting the report.

    Returns:
        VerificationReportResponse: The full verification report,
            including evidence, reasoning, and confidence scores.

    Raises:
        HTTPException: If the report does not exist or does not belong
            to the current user.
    """
    try:
        return await verification_service.get_report(
            report_id, user_id=current_user.id
        )
    except verification_service.ReportNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Verification report not found",
        ) from exc


@router.get(
    "/reports/{report_id}/details",
    response_model=VerificationReportResponse,
    summary="Retrieve detailed breakdown of a verification report",
)
async def get_report_details(
    report_id: UUID,
    current_user: Annotated[UserResponse, Depends(get_current_user)],
) -> VerificationReportResponse:
    """Retrieve an in-depth breakdown of a verification report, including
    per-claim reasoning steps and source-level evidence analysis.

    Args:
        report_id: Unique identifier of the verification report.
        current_user: The authenticated user requesting the details.

    Returns:
        VerificationReportResponse: The detailed verification report.

    Raises:
        HTTPException: If the report does not exist or does not belong
            to the current user.
    """
    try:
        return await verification_service.get_report_details(
            report_id, user_id=current_user.id
        )
    except verification_service.ReportNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Verification report not found",
        ) from exc


@router.post(
    "/reports/{report_id}/export",
    summary="Export a verification report in a given format",
)
async def export_report(
    report_id: UUID,
    payload: ReportExportRequest,
    current_user: Annotated[UserResponse, Depends(get_current_user)],
) -> Response:
    """Export a verification report as a downloadable file.

    Args:
        report_id: Unique identifier of the verification report.
        payload: Export options, such as the target format (e.g. PDF,
            JSON, CSV).
        current_user: The authenticated user requesting the export.

    Returns:
        Response: The exported report as a raw, downloadable byte
            stream with an appropriate media type.

    Raises:
        HTTPException: If the report does not exist, does not belong to
            the current user, or the export format is unsupported.
    """
    try:
        exported = await verification_service.export_report(
            report_id, payload, user_id=current_user.id
        )
    except verification_service.ReportNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Verification report not found",
        ) from exc
    except verification_service.UnsupportedExportFormatError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=str(exc),
        ) from exc

    return Response(
        content=exported.content,
        media_type=exported.media_type,
        headers={
            "Content-Disposition": f'attachment; filename="{exported.filename}"'
        },
    )


@router.get(
    "/history",
    response_model=list[VerificationHistoryResponse],
    summary="Retrieve the current user's verification history",
)
async def get_verification_history(
    current_user: Annotated[UserResponse, Depends(get_current_user)],
    limit: int = 20,
    offset: int = 0,
) -> list[VerificationHistoryResponse]:
    """Retrieve a paginated list of the current user's past verification
    reports.

    Args:
        current_user: The authenticated user whose history is requested.
        limit: Maximum number of records to return.
        offset: Number of records to skip, for pagination.

    Returns:
        list[VerificationHistoryResponse]: A page of past verification
            reports, ordered by most recent first.

    Raises:
        HTTPException: If the pagination parameters are invalid.
    """
    if limit <= 0 or offset < 0:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="'limit' must be positive and 'offset' must be non-negative",
        )

    return await verification_service.get_user_verification_history(
        user_id=current_user.id, limit=limit, offset=offset
    )