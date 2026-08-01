"""Research service layer.

Implements the business logic for research and content processing:
submitting research requests, ingesting uploaded documents and URLs,
running them through the Content Intelligence Engine, persisting
results, and managing research history. Contains no FastAPI routes.
"""

import os
from typing import Any
from uuid import UUID

from fastapi import UploadFile
from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from core.config import settings
from core.system import get_logger
from database.database import async_session_factory
from database.models import (
    ContentSource,
    ExtractedClaim,
    ResearchProject,
    ResearchStatus,
    SourceType,
)
from database.schemas import (
    ClaimExtractionResponse,
    ClaimResponse,
    ResearchHistoryResponse,
    ResearchRequest,
    ResearchResponse,
    URLAnalysisRequest,
)
from engines.content.analysis import build_content_summary, generate_embedding
from engines.content.claims import ExtractedClaimCandidate, extract_claims
from engines.content.pipeline import ContentPipelineError, run_content_pipeline
from engines.content.preprocess import preprocess_text
from utils.helpers import ensure_directory, unique_filename
from utils.validators import (
    ValidationError,
    validate_file_extension,
    validate_file_size,
    validate_url,
)

logger = get_logger("trustlens.engine")


# ----------------------------------------------------------------------
# Service-level exceptions
# ----------------------------------------------------------------------


class InvalidResearchRequestError(Exception):
    """Raised when a research request payload is invalid or unusable."""


class UnsupportedFileTypeError(Exception):
    """Raised when an uploaded file's type is not supported."""


class FileTooLargeError(Exception):
    """Raised when an uploaded file exceeds the maximum allowed size."""


class InvalidURLError(Exception):
    """Raised when a submitted URL is malformed or disallowed."""


class ContentFetchError(Exception):
    """Raised when content could not be fetched or processed."""


class ResearchSessionNotFoundError(Exception):
    """Raised when a research session cannot be located for a user."""


# ----------------------------------------------------------------------
# Internal helpers
# ----------------------------------------------------------------------


def _project_to_response(project: ResearchProject) -> ResearchResponse:
    """Convert a ``ResearchProject`` ORM instance into its response
    schema.

    Args:
        project: The ORM instance to convert.

    Returns:
        ResearchResponse: The serialized research project.
    """
    return ResearchResponse.model_validate(project)


def _claim_to_response(claim: ExtractedClaim) -> ClaimResponse:
    """Convert an ``ExtractedClaim`` ORM instance into its response
    schema.

    Args:
        claim: The ORM instance to convert.

    Returns:
        ClaimResponse: The serialized claim.
    """
    return ClaimResponse.model_validate(claim)


async def _get_owned_project(
    session: AsyncSession, project_id: UUID, user_id: UUID
) -> ResearchProject:
    """Fetch a research project, ensuring it belongs to the given user.

    Args:
        session: The active database session.
        project_id: Unique identifier of the research project.
        user_id: Unique identifier of the requesting user.

    Returns:
        ResearchProject: The matching research project.

    Raises:
        ResearchSessionNotFoundError: If no matching project exists for
            this user.
    """
    result = await session.execute(
        select(ResearchProject).where(
            ResearchProject.id == project_id, ResearchProject.owner_id == user_id
        )
    )
    project = result.scalar_one_or_none()

    if project is None:
        raise ResearchSessionNotFoundError(
            f"Research session {project_id} not found for this user"
        )

    return project


async def _persist_claims(
    session: AsyncSession,
    project_id: UUID,
    source_id: UUID,
    candidates: list[ExtractedClaimCandidate],
) -> list[ExtractedClaim]:
    """Persist a list of extracted claim candidates as ORM rows.

    Args:
        session: The active database session.
        project_id: The research project the claims belong to.
        source_id: The content source the claims were extracted from.
        candidates: The claim candidates produced by the content
            pipeline.

    Returns:
        list[ExtractedClaim]: The newly created, persisted claim rows.
    """
    claim_rows: list[ExtractedClaim] = []

    for candidate in candidates:
        claim_row = ExtractedClaim(
            project_id=project_id,
            source_id=source_id,
            claim_text=candidate.text,
            context_snippet=candidate.original_sentence,
            topic=candidate.topic,
            confidence_score=candidate.confidence,
        )
        session.add(claim_row)
        claim_rows.append(claim_row)

    await session.flush()
    return claim_rows


async def _run_text_analysis(text: str) -> dict[str, Any]:
    """Run preprocessing, analysis, and claim extraction directly on
    raw text (bypassing the content-loading stage).

    Used for research requests submitted as raw text rather than a
    file or URL.

    Args:
        text: The raw text to analyze.

    Returns:
        dict[str, Any]: A dictionary with ``"cleaned_text"``,
            ``"summary"``, ``"embedding"``, and ``"claims"``.

    Raises:
        ContentFetchError: If any analysis stage fails.
    """
    try:
        preprocessed = preprocess_text(text)
        cleaned_text = preprocessed["cleaned_text"]
        summary = build_content_summary(cleaned_text)
        embedding = generate_embedding(cleaned_text)
        claims = extract_claims(cleaned_text)
    except Exception as exc:
        raise ContentFetchError("Failed to analyze submitted text") from exc

    return {
        "cleaned_text": cleaned_text,
        "summary": summary,
        "embedding": embedding,
        "claims": claims,
    }


# ----------------------------------------------------------------------
# Submit research request (raw text / metadata-only)
# ----------------------------------------------------------------------


async def create_research_session(
    payload: ResearchRequest, user_id: UUID
) -> ResearchResponse:
    """Create a new research session, optionally analyzing submitted
    raw text.

    Args:
        payload: The research request details.
        user_id: Unique identifier of the requesting user.

    Returns:
        ResearchResponse: The created research session.

    Raises:
        InvalidResearchRequestError: If the request payload cannot be
            processed.
    """
    if not payload.title.strip():
        raise InvalidResearchRequestError("Research request must include a title")

    async with async_session_factory() as session:
        project = ResearchProject(
            owner_id=user_id,
            title=payload.title,
            description=payload.description,
            status=ResearchStatus.PENDING,
        )
        session.add(project)
        await session.flush()

        if payload.raw_text:
            project.status = ResearchStatus.PROCESSING
            await session.flush()

            try:
                analysis = await _run_text_analysis(payload.raw_text)
            except ContentFetchError as exc:
                project.status = ResearchStatus.FAILED
                await session.commit()
                raise InvalidResearchRequestError(str(exc)) from exc

            source = ContentSource(
                project_id=project.id,
                source_type=SourceType.TEXT,
                raw_text=analysis["cleaned_text"],
                is_processed=True,
            )
            session.add(source)
            await session.flush()

            await _persist_claims(session, project.id, source.id, analysis["claims"])

            project.status = ResearchStatus.COMPLETED

        await session.commit()
        await session.refresh(project)

        logger.info("Created research session | project_id=%s | user_id=%s", project.id, user_id)
        return _project_to_response(project)


# ----------------------------------------------------------------------
# Process uploaded content
# ----------------------------------------------------------------------


async def process_uploaded_document(file: UploadFile, user_id: UUID) -> ResearchResponse:
    """Process an uploaded document through the content pipeline and
    persist the resulting research session.

    Args:
        file: The uploaded file to process.
        user_id: Unique identifier of the requesting user.

    Returns:
        ResearchResponse: The created research session referencing the
            uploaded document.

    Raises:
        UnsupportedFileTypeError: If the file's extension is not
            supported.
        FileTooLargeError: If the file exceeds the maximum allowed
            size.
        ContentFetchError: If the content pipeline fails to process the
            uploaded file.
    """
    filename = file.filename or "uploaded_file"

    try:
        extension = validate_file_extension(filename)
    except ValidationError as exc:
        raise UnsupportedFileTypeError(str(exc)) from exc

    contents = await file.read()

    try:
        validate_file_size(len(contents), max_size_mb=settings.MAX_UPLOAD_SIZE_MB)
    except ValidationError as exc:
        raise FileTooLargeError(str(exc)) from exc

    upload_dir = ensure_directory(settings.UPLOAD_DIR)
    stored_name = unique_filename(filename)
    stored_path = os.path.join(upload_dir, stored_name)

    with open(stored_path, "wb") as out_file:
        out_file.write(contents)

    source_type = _resolve_source_type(extension)

    async with async_session_factory() as session:
        project = ResearchProject(
            owner_id=user_id,
            title=os.path.splitext(filename)[0][:255] or "Untitled Document",
            status=ResearchStatus.PROCESSING,
        )
        session.add(project)
        await session.flush()

        source = ContentSource(
            project_id=project.id,
            source_type=source_type,
            file_path=stored_path,
        )
        session.add(source)
        await session.flush()

        try:
            result = await run_content_pipeline(stored_path)
        except ContentPipelineError as exc:
            project.status = ResearchStatus.FAILED
            await session.commit()
            raise ContentFetchError(f"Failed to process uploaded document: {exc.message}") from exc

        source.raw_text = result.raw_text
        source.language = result.language
        source.extracted_metadata = str(result.metadata)
        source.is_processed = True

        await _persist_claims(session, project.id, source.id, result.claims)

        project.status = ResearchStatus.COMPLETED

        await session.commit()
        await session.refresh(project)

        logger.info(
            "Processed uploaded document | project_id=%s | user_id=%s | claims=%s",
            project.id,
            user_id,
            len(result.claims),
        )
        return _project_to_response(project)


def _resolve_source_type(extension: str) -> SourceType:
    """Map a file extension to its corresponding ``SourceType``.

    Args:
        extension: The lower-cased file extension, including the
            leading dot (e.g. ``".pdf"``).

    Returns:
        SourceType: The resolved source type, defaulting to
            ``SourceType.DOCUMENT`` for unrecognized extensions.
    """
    image_extensions = {".png", ".jpg", ".jpeg", ".webp", ".bmp"}
    audio_extensions = {".mp3", ".wav", ".m4a", ".flac"}
    video_extensions = {".mp4", ".mov", ".mkv", ".avi"}
    text_extensions = {".txt", ".md"}

    if extension in image_extensions:
        return SourceType.IMAGE
    if extension in audio_extensions:
        return SourceType.AUDIO
    if extension in video_extensions:
        return SourceType.VIDEO
    if extension in text_extensions:
        return SourceType.TEXT
    return SourceType.DOCUMENT


# ----------------------------------------------------------------------
# Process URLs
# ----------------------------------------------------------------------


async def analyze_url_content(
    payload: URLAnalysisRequest, user_id: UUID
) -> ResearchResponse:
    """Fetch and analyze content from a URL through the content
    pipeline, persisting the resulting research session.

    Args:
        payload: The URL analysis request.
        user_id: Unique identifier of the requesting user.

    Returns:
        ResearchResponse: The created research session referencing the
            analyzed URL.

    Raises:
        InvalidURLError: If the submitted URL is malformed.
        ContentFetchError: If the URL's content could not be fetched or
            processed.
    """
    try:
        url = validate_url(payload.url)
    except ValidationError as exc:
        raise InvalidURLError(str(exc)) from exc

    async with async_session_factory() as session:
        project = ResearchProject(
            owner_id=user_id,
            title=payload.project_title or url[:255],
            status=ResearchStatus.PROCESSING,
        )
        session.add(project)
        await session.flush()

        source = ContentSource(
            project_id=project.id,
            source_type=SourceType.URL,
            original_url=url,
        )
        session.add(source)
        await session.flush()

        try:
            result = await run_content_pipeline(url)
        except ContentPipelineError as exc:
            project.status = ResearchStatus.FAILED
            await session.commit()
            raise ContentFetchError(f"Failed to fetch or process URL content: {exc.message}") from exc

        source.raw_text = result.raw_text
        source.language = result.language
        source.extracted_metadata = str(result.metadata)
        source.is_processed = True

        await _persist_claims(session, project.id, source.id, result.claims)

        project.status = ResearchStatus.COMPLETED

        await session.commit()
        await session.refresh(project)

        logger.info(
            "Processed URL content | project_id=%s | user_id=%s | url=%s",
            project.id,
            user_id,
            url,
        )
        return _project_to_response(project)


# ----------------------------------------------------------------------
# Retrieve extracted claims
# ----------------------------------------------------------------------


async def get_extracted_claims(
    session_id: UUID, user_id: UUID
) -> ClaimExtractionResponse:
    """Retrieve all claims extracted for a given research session.

    Args:
        session_id: Unique identifier of the research session.
        user_id: Unique identifier of the requesting user.

    Returns:
        ClaimExtractionResponse: The claims extracted for the session.

    Raises:
        ResearchSessionNotFoundError: If the session does not exist or
            does not belong to the user.
    """
    async with async_session_factory() as session:
        project = await _get_owned_project(session, session_id, user_id)

        result = await session.execute(
            select(ExtractedClaim)
            .where(ExtractedClaim.project_id == project.id)
            .order_by(ExtractedClaim.created_at.asc())
        )
        claim_rows = result.scalars().all()

        return ClaimExtractionResponse(
            project_id=project.id,
            claims=[_claim_to_response(claim) for claim in claim_rows],
            total_claims=len(claim_rows),
        )


# ----------------------------------------------------------------------
# Retrieve research history
# ----------------------------------------------------------------------


async def get_user_research_history(
    user_id: UUID, limit: int = 20, offset: int = 0
) -> list[ResearchHistoryResponse]:
    """Retrieve a paginated list of a user's past research sessions.

    Args:
        user_id: Unique identifier of the requesting user.
        limit: Maximum number of records to return.
        offset: Number of records to skip, for pagination.

    Returns:
        list[ResearchHistoryResponse]: A page of past research
            sessions, ordered by most recently created first.
    """
    async with async_session_factory() as session:
        result = await session.execute(
            select(ResearchProject)
            .where(ResearchProject.owner_id == user_id)
            .order_by(ResearchProject.created_at.desc())
            .limit(limit)
            .offset(offset)
        )
        projects = result.scalars().all()

        return [ResearchHistoryResponse.model_validate(project) for project in projects]


async def count_user_research_sessions(user_id: UUID) -> int:
    """Count the total number of research sessions owned by a user.

    Args:
        user_id: Unique identifier of the requesting user.

    Returns:
        int: The total number of research sessions.
    """
    async with async_session_factory() as session:
        result = await session.execute(
            select(func.count()).select_from(ResearchProject).where(
                ResearchProject.owner_id == user_id
            )
        )
        return int(result.scalar_one())


# ----------------------------------------------------------------------
# Delete research sessions
# ----------------------------------------------------------------------


async def delete_research_session(session_id: UUID, user_id: UUID) -> None:
    """Delete a research session and its associated data.

    Args:
        session_id: Unique identifier of the research session to
            delete.
        user_id: Unique identifier of the requesting user.

    Raises:
        ResearchSessionNotFoundError: If the session does not exist or
            does not belong to the user.
    """
    async with async_session_factory() as session:
        project = await _get_owned_project(session, session_id, user_id)

        await session.execute(
            delete(ResearchProject).where(ResearchProject.id == project.id)
        )
        await session.commit()

        logger.info("Deleted research session | project_id=%s | user_id=%s", session_id, user_id)