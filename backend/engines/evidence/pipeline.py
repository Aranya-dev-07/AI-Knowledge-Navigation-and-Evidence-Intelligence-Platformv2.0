"""Content Intelligence Engine orchestration pipeline.

Coordinates the full content-understanding workflow — loading,
preprocessing, NLP analysis, and claim extraction — into a single
async entry point, returning a unified, structured pipeline result.
Contains no API endpoints; intended to be invoked from the service
layer.
"""

import asyncio
import time
from dataclasses import dataclass, field
from enum import StrEnum
from typing import Any

from core.system import EngineProcessingError, get_logger
from engines.content.analysis import build_content_summary, generate_embedding
from engines.content.claims import ExtractedClaimCandidate, extract_claims
from engines.content.loaders import ContentType, LoadedContent, load_content
from engines.content.preprocess import enrich_metadata, preprocess_text

logger = get_logger("trustlens.engine")


# ----------------------------------------------------------------------
# Pipeline result models
# ----------------------------------------------------------------------


class PipelineStage(StrEnum):
    """Named stages of the content intelligence pipeline."""

    LOADING = "loading"
    PREPROCESSING = "preprocessing"
    ANALYSIS = "analysis"
    CLAIM_EXTRACTION = "claim_extraction"


@dataclass
class ContentPipelineResult:
    """The unified output of the content intelligence pipeline.

    Attributes:
        source: The original source (file path or URL) that was
            processed.
        content_type: The detected content type of the source.
        raw_text: The unprocessed text extracted by the loader.
        cleaned_text: The cleaned and normalized text.
        language: Detected language code, if identified.
        sentences: Segmented sentences from the cleaned text.
        entities: Named entities identified in the content.
        keywords: Extracted keywords/keyphrases.
        topics: Extracted topic labels with confidence scores.
        embedding: Semantic embedding vector for the cleaned text.
        claims: Extracted factual claim candidates.
        metadata: Combined metadata from loading, preprocessing, and
            analysis stages.
        statistics: Basic document statistics (word/sentence counts,
            etc.).
        processing_time_seconds: Total wall-clock time taken to run the
            pipeline.
        completed_stages: The pipeline stages that completed
            successfully.
    """

    source: str
    content_type: ContentType
    raw_text: str
    cleaned_text: str
    language: str | None
    sentences: list[str]
    entities: list[dict[str, Any]]
    keywords: list[dict[str, Any]]
    topics: list[dict[str, Any]]
    embedding: list[float]
    claims: list[ExtractedClaimCandidate]
    metadata: dict[str, Any]
    statistics: dict[str, Any]
    processing_time_seconds: float
    completed_stages: list[PipelineStage] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        """Convert this pipeline result into a plain, JSON-serializable
        dictionary.

        Returns:
            dict[str, Any]: A dictionary representation of the pipeline
                result, with nested claim objects serialized as well.
        """
        return {
            "source": self.source,
            "content_type": self.content_type.value,
            "raw_text": self.raw_text,
            "cleaned_text": self.cleaned_text,
            "language": self.language,
            "sentences": self.sentences,
            "entities": self.entities,
            "keywords": self.keywords,
            "topics": self.topics,
            "embedding": self.embedding,
            "claims": [claim.to_dict() for claim in self.claims],
            "metadata": self.metadata,
            "statistics": self.statistics,
            "processing_time_seconds": self.processing_time_seconds,
            "completed_stages": [stage.value for stage in self.completed_stages],
        }


class ContentPipelineError(EngineProcessingError):
    """Raised when the content intelligence pipeline fails to process a
    source.

    Attributes:
        stage: The pipeline stage during which the failure occurred.
    """

    def __init__(self, stage: PipelineStage, message: str, details: dict[str, Any] | None = None) -> None:
        """Initialize the pipeline error.

        Args:
            stage: The pipeline stage during which the failure
                occurred.
            message: A human-readable description of the failure.
            details: Optional structured context about the error.
        """
        super().__init__(message, details=details)
        self.stage = stage


# ----------------------------------------------------------------------
# Individual stage runners
# ----------------------------------------------------------------------


async def _run_loading_stage(source: str, **loader_options: Any) -> LoadedContent:
    """Run the content loading stage.

    Args:
        source: A local file path or URL to load.
        **loader_options: Additional options forwarded to the loader.

    Returns:
        LoadedContent: The loaded content object.

    Raises:
        ContentPipelineError: If the source cannot be loaded.
    """
    try:
        return await load_content(source, **loader_options)
    except Exception as exc:
        raise ContentPipelineError(
            stage=PipelineStage.LOADING,
            message=f"Failed to load content from source: {source}",
            details={"source": source, "error": str(exc)},
        ) from exc


async def _run_preprocessing_stage(raw_text: str) -> dict[str, Any]:
    """Run the text preprocessing stage in a worker thread.

    Args:
        raw_text: The raw text extracted by the loader.

    Returns:
        dict[str, Any]: The preprocessing result, as returned by
            ``preprocess_text``.

    Raises:
        ContentPipelineError: If preprocessing fails.
    """
    try:
        return await asyncio.to_thread(preprocess_text, raw_text)
    except Exception as exc:
        raise ContentPipelineError(
            stage=PipelineStage.PREPROCESSING,
            message="Failed to preprocess extracted text",
            details={"error": str(exc)},
        ) from exc


async def _run_analysis_stage(cleaned_text: str) -> tuple[dict[str, Any], list[float]]:
    """Run the NLP analysis stage in a worker thread.

    Args:
        cleaned_text: The cleaned and normalized text to analyze.

    Returns:
        tuple[dict[str, Any], list[float]]: A tuple of the content
            summary (entities, keywords, topics, etc.) and the semantic
            embedding vector.

    Raises:
        ContentPipelineError: If analysis fails.
    """
    try:
        summary = await asyncio.to_thread(build_content_summary, cleaned_text)
        embedding = await asyncio.to_thread(generate_embedding, cleaned_text)
        return summary, embedding
    except Exception as exc:
        raise ContentPipelineError(
            stage=PipelineStage.ANALYSIS,
            message="Failed to analyze cleaned text",
            details={"error": str(exc)},
        ) from exc


async def _run_claim_extraction_stage(cleaned_text: str) -> list[ExtractedClaimCandidate]:
    """Run the claim extraction stage in a worker thread.

    Args:
        cleaned_text: The cleaned and normalized text to extract claims
            from.

    Returns:
        list[ExtractedClaimCandidate]: The extracted claim candidates.

    Raises:
        ContentPipelineError: If claim extraction fails.
    """
    try:
        return await asyncio.to_thread(extract_claims, cleaned_text)
    except Exception as exc:
        raise ContentPipelineError(
            stage=PipelineStage.CLAIM_EXTRACTION,
            message="Failed to extract claims from cleaned text",
            details={"error": str(exc)},
        ) from exc


# ----------------------------------------------------------------------
# Full pipeline orchestration
# ----------------------------------------------------------------------


async def run_content_pipeline(
    source: str,
    skip_claim_extraction: bool = False,
    loader_options: dict[str, Any] | None = None,
) -> ContentPipelineResult:
    """Run the complete content intelligence pipeline for a given
    source.

    Executes, in order: content loading, text preprocessing, NLP
    analysis (entities, keywords, topics, embeddings), and factual
    claim extraction. Each stage's failure is wrapped in a
    ``ContentPipelineError`` identifying the stage that failed.

    Args:
        source: A local file path or URL to process.
        skip_claim_extraction: If ``True``, skip the claim extraction
            stage (useful for previewing analysis without the cost of
            claim classification). Defaults to ``False``.
        loader_options: Optional keyword arguments forwarded to the
            content loader (e.g. ``languages`` for images, ``model_name``
            for audio/video).

    Returns:
        ContentPipelineResult: The unified result of the pipeline run.

    Raises:
        ContentPipelineError: If any pipeline stage fails.
    """
    start_time = time.monotonic()
    completed_stages: list[PipelineStage] = []

    logger.info("Starting content pipeline | source=%s", source)

    loaded = await _run_loading_stage(source, **(loader_options or {}))
    completed_stages.append(PipelineStage.LOADING)

    preprocessed = await _run_preprocessing_stage(loaded.text)
    completed_stages.append(PipelineStage.PREPROCESSING)

    cleaned_text = preprocessed["cleaned_text"]

    summary, embedding = await _run_analysis_stage(cleaned_text)
    completed_stages.append(PipelineStage.ANALYSIS)

    claims: list[ExtractedClaimCandidate] = []
    if not skip_claim_extraction:
        claims = await _run_claim_extraction_stage(cleaned_text)
        completed_stages.append(PipelineStage.CLAIM_EXTRACTION)

    metadata = enrich_metadata(cleaned_text, existing_metadata=loaded.metadata)
    metadata["entity_counts"] = summary.get("entity_counts", {})
    metadata["primary_topic"] = summary.get("primary_topic")

    processing_time = round(time.monotonic() - start_time, 4)

    logger.info(
        "Completed content pipeline | source=%s | claims=%s | duration_s=%s",
        source,
        len(claims),
        processing_time,
    )

    return ContentPipelineResult(
        source=source,
        content_type=loaded.content_type,
        raw_text=loaded.text,
        cleaned_text=cleaned_text,
        language=preprocessed["language"].get("language"),
        sentences=preprocessed["sentences"],
        entities=summary.get("entities", []),
        keywords=summary.get("keywords", []),
        topics=summary.get("topics", []),
        embedding=embedding,
        claims=claims,
        metadata=metadata,
        statistics=preprocessed["statistics"],
        processing_time_seconds=processing_time,
        completed_stages=completed_stages,
    )


async def run_content_pipeline_batch(
    sources: list[str],
    skip_claim_extraction: bool = False,
    loader_options: dict[str, Any] | None = None,
) -> list[ContentPipelineResult | ContentPipelineError]:
    """Run the content intelligence pipeline for multiple sources
    concurrently.

    Individual failures do not abort the batch; failed sources are
    represented by their raised ``ContentPipelineError`` in the
    returned list, at the same index as the corresponding source.

    Args:
        sources: The list of local file paths or URLs to process.
        skip_claim_extraction: If ``True``, skip claim extraction for
            all sources. Defaults to ``False``.
        loader_options: Optional keyword arguments forwarded to the
            content loader for every source.

    Returns:
        list[ContentPipelineResult | ContentPipelineError]: One result
            (or error) per input source, in the same order.
    """

    async def _run_single(source: str) -> ContentPipelineResult | ContentPipelineError:
        """Run the pipeline for one source, capturing errors instead of
        raising.

        Args:
            source: A local file path or URL to process.

        Returns:
            ContentPipelineResult | ContentPipelineError: The pipeline
                result, or the error raised while processing it.
        """
        try:
            return await run_content_pipeline(
                source,
                skip_claim_extraction=skip_claim_extraction,
                loader_options=loader_options,
            )
        except ContentPipelineError as exc:
            logger.error("Pipeline failed for source | source=%s | stage=%s", source, exc.stage)
            return exc

    return await asyncio.gather(*(_run_single(source) for source in sources))