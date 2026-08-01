"""Research API routes.

This module exposes endpoints for content ingestion and evidence
discovery, including submitting research requests, uploading documents,
analyzing URLs, extracting factual claims, and managing research
history.
"""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile, status

from api.routes.auth import get_current_user
from database.schemas import (
    ClaimExtractionResponse,
    ResearchHistoryResponse,
    ResearchRequest,
    ResearchResponse,
    URLAnalysisRequest,
    UserResponse,
)
from services import research_service

router = APIRouter(prefix="/research", tags=["Research"])


@router.post(
    "/submit",
    response_model=ResearchResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Submit a new research request",
)
async def submit_research(
    payload: ResearchRequest,
    current_user: Annotated[UserResponse, Depends(get_current_user)],
) -> ResearchResponse:
    """Submit a new research request for content analysis.

    Args:
        payload: Research request details, such as raw text, topic, or
            configuration options for the content pipeline.
        current_user: The authenticated user submitting the request.

    Returns:
        ResearchResponse: The created research session with its initial
            status.

    Raises:
        HTTPException: If the request payload is invalid or the research
            session could not be created.
    """
    try:
        return await research_service.create_research_session(
            payload, user_id=current_user.id
        )
    except research_service.InvalidResearchRequestError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=str(exc),
        ) from exc


@router.post(
    "/upload",
    response_model=ResearchResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Upload a document for research analysis",
)
async def upload_document(
    current_user: Annotated[UserResponse, Depends(get_current_user)],
    file: UploadFile = File(...),
) -> ResearchResponse:
    """Upload a document (PDF, image, audio, etc.) for content analysis.

    Args:
        current_user: The authenticated user uploading the document.
        file: The uploaded file, provided as multipart/form-data.

    Returns:
        ResearchResponse: The created research session referencing the
            uploaded document.

    Raises:
        HTTPException: If the file type is unsupported, the file exceeds
            the allowed size, or processing fails.
    """
    try:
        return await research_service.process_uploaded_document(
            file, user_id=current_user.id
        )
    except research_service.UnsupportedFileTypeError as exc:
        raise HTTPException(
            status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
            detail=str(exc),
        ) from exc
    except research_service.FileTooLargeError as exc:
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail=str(exc),
        ) from exc


@router.post(
    "/analyze-url",
    response_model=ResearchResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Analyze content from a URL",
)
async def analyze_url(
    payload: URLAnalysisRequest,
    current_user: Annotated[UserResponse, Depends(get_current_user)],
) -> ResearchResponse:
    """Fetch and analyze content from a given URL.

    Args:
        payload: Contains the target URL and optional analysis options.
        current_user: The authenticated user requesting the analysis.

    Returns:
        ResearchResponse: The created research session referencing the
            analyzed URL.

    Raises:
        HTTPException: If the URL is invalid, unreachable, or the content
            could not be retrieved.
    """
    try:
        return await research_service.analyze_url_content(
            payload, user_id=current_user.id
        )
    except research_service.InvalidURLError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=str(exc),
        ) from exc
    except research_service.ContentFetchError as exc:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=str(exc),
        ) from exc


@router.get(
    "/{session_id}/claims",
    response_model=ClaimExtractionResponse,
    summary="Extract factual claims for a research session",
)
async def extract_claims(
    session_id: UUID,
    current_user: Annotated[UserResponse, Depends(get_current_user)],
) -> ClaimExtractionResponse:
    """Extract factual claims identified within a research session.

    Args:
        session_id: Unique identifier of the research session.
        current_user: The authenticated user requesting the claims.

    Returns:
        ClaimExtractionResponse: The extracted claims and related
            metadata.

    Raises:
        HTTPException: If the research session does not exist or does not
            belong to the current user.
    """
    try:
        return await research_service.get_extracted_claims(
            session_id, user_id=current_user.id
        )
    except research_service.ResearchSessionNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Research session not found",
        ) from exc


@router.get(
    "/history",
    response_model=list[ResearchHistoryResponse],
    summary="Retrieve the current user's research history",
)
async def get_research_history(
    current_user: Annotated[UserResponse, Depends(get_current_user)],
    limit: int = 20,
    offset: int = 0,
) -> list[ResearchHistoryResponse]:
    """Retrieve a paginated list of the current user's past research
    sessions.

    Args:
        current_user: The authenticated user whose history is requested.
        limit: Maximum number of records to return.
        offset: Number of records to skip, for pagination.

    Returns:
        list[ResearchHistoryResponse]: A page of past research sessions,
            ordered by most recent first.

    Raises:
        HTTPException: If the pagination parameters are invalid.
    """
    if limit <= 0 or offset < 0:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="'limit' must be positive and 'offset' must be non-negative",
        )

    return await research_service.get_user_research_history(
        user_id=current_user.id, limit=limit, offset=offset
    )


@router.delete(
    "/{session_id}",
    status_code=status.HTTP_200_OK,
    summary="Delete a research session",
)
async def delete_research_session(
    session_id: UUID,
    current_user: Annotated[UserResponse, Depends(get_current_user)],
) -> dict[str, str]:
    """Delete a research session and its associated data.

    Args:
        session_id: Unique identifier of the research session to delete.
        current_user: The authenticated user requesting the deletion.

    Returns:
        dict[str, str]: A standardized confirmation message.

    Raises:
        HTTPException: If the research session does not exist or does not
            belong to the current user.
    """
    try:
        await research_service.delete_research_session(
            session_id, user_id=current_user.id
        )
    except research_service.ResearchSessionNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Research session not found",
        ) from exc

    return {"status": "success", "message": "Research session deleted"}