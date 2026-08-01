"""Content ingestion loaders.

Implements loaders for the content types supported by the Content
Intelligence Engine: local files, PDFs, images (via OCR), web pages,
audio, and video. Each loader normalizes its source into a unified
``LoadedContent`` object. Contains no business/analysis logic — only
raw content and metadata extraction.
"""

import mimetypes
import os
from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import StrEnum
from typing import Any

import fitz  # PyMuPDF
import httpx
import whisper
from bs4 import BeautifulSoup
from easyocr import Reader as EasyOCRReader

from core.system import get_logger

logger = get_logger("trustlens.engine")


# ----------------------------------------------------------------------
# Content type detection
# ----------------------------------------------------------------------


class ContentType(StrEnum):
    """Enumerates the content types recognized by the loading layer."""

    TEXT = "text"
    PDF = "pdf"
    IMAGE = "image"
    WEB_PAGE = "web_page"
    AUDIO = "audio"
    VIDEO = "video"
    UNKNOWN = "unknown"


_EXTENSION_TYPE_MAP: dict[str, ContentType] = {
    ".txt": ContentType.TEXT,
    ".md": ContentType.TEXT,
    ".pdf": ContentType.PDF,
    ".png": ContentType.IMAGE,
    ".jpg": ContentType.IMAGE,
    ".jpeg": ContentType.IMAGE,
    ".webp": ContentType.IMAGE,
    ".bmp": ContentType.IMAGE,
    ".mp3": ContentType.AUDIO,
    ".wav": ContentType.AUDIO,
    ".m4a": ContentType.AUDIO,
    ".flac": ContentType.AUDIO,
    ".mp4": ContentType.VIDEO,
    ".mov": ContentType.VIDEO,
    ".mkv": ContentType.VIDEO,
    ".avi": ContentType.VIDEO,
}


def detect_content_type(source: str) -> ContentType:
    """Detect the content type of a source based on its extension or
    scheme.

    Args:
        source: A local file path or a URL.

    Returns:
        ContentType: The detected content type. Returns
            ``ContentType.WEB_PAGE`` for http(s) URLs, or
            ``ContentType.UNKNOWN`` if the type cannot be determined.
    """
    if source.startswith(("http://", "https://")):
        return ContentType.WEB_PAGE

    _, extension = os.path.splitext(source.lower())
    return _EXTENSION_TYPE_MAP.get(extension, ContentType.UNKNOWN)


# ----------------------------------------------------------------------
# Unified content object
# ----------------------------------------------------------------------


@dataclass
class LoadedContent:
    """A normalized representation of ingested content, regardless of
    its original source or format.

    Attributes:
        content_type: The detected type of the source content.
        source: The original file path or URL the content was loaded
            from.
        text: The extracted plain-text representation of the content.
        metadata: Source-specific metadata (e.g. page count, dimensions,
            duration, HTTP headers).
        loaded_at: Timestamp indicating when the content was loaded.
    """

    content_type: ContentType
    source: str
    text: str
    metadata: dict[str, Any] = field(default_factory=dict)
    loaded_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))


# ----------------------------------------------------------------------
# Metadata extraction
# ----------------------------------------------------------------------


def extract_file_metadata(file_path: str) -> dict[str, Any]:
    """Extract basic filesystem metadata for a local file.

    Args:
        file_path: Path to the local file.

    Returns:
        dict[str, Any]: Metadata including file size, MIME type, and
            modification time.

    Raises:
        FileNotFoundError: If the file does not exist.
    """
    if not os.path.isfile(file_path):
        raise FileNotFoundError(f"File not found: {file_path}")

    stat = os.stat(file_path)
    mime_type, _ = mimetypes.guess_type(file_path)

    return {
        "file_name": os.path.basename(file_path),
        "file_size_bytes": stat.st_size,
        "mime_type": mime_type,
        "modified_at": datetime.fromtimestamp(stat.st_mtime, tz=timezone.utc).isoformat(),
    }


# ----------------------------------------------------------------------
# Local file loader
# ----------------------------------------------------------------------


def load_local_file(file_path: str, encoding: str = "utf-8") -> LoadedContent:
    """Load a plain-text local file into a unified content object.

    Args:
        file_path: Path to the local text file.
        encoding: Text encoding to use when reading the file. Defaults
            to ``"utf-8"``.

    Returns:
        LoadedContent: The loaded text content and associated metadata.

    Raises:
        FileNotFoundError: If the file does not exist.
        UnicodeDecodeError: If the file cannot be decoded with the given
            encoding.
    """
    metadata = extract_file_metadata(file_path)

    with open(file_path, encoding=encoding) as file_obj:
        text = file_obj.read()

    logger.info("Loaded local text file | path=%s | size=%s", file_path, metadata["file_size_bytes"])

    return LoadedContent(
        content_type=ContentType.TEXT,
        source=file_path,
        text=text,
        metadata=metadata,
    )


# ----------------------------------------------------------------------
# PDF loader
# ----------------------------------------------------------------------


def load_pdf(file_path: str) -> LoadedContent:
    """Load and extract text from a PDF file using PyMuPDF.

    Args:
        file_path: Path to the local PDF file.

    Returns:
        LoadedContent: The extracted text (concatenated across pages)
            and PDF-specific metadata (page count, document info).

    Raises:
        FileNotFoundError: If the file does not exist.
        RuntimeError: If the PDF cannot be opened or parsed.
    """
    metadata = extract_file_metadata(file_path)

    try:
        document = fitz.open(file_path)
    except Exception as exc:
        raise RuntimeError(f"Failed to open PDF: {file_path}") from exc

    try:
        page_texts = [page.get_text() for page in document]
        metadata.update(
            page_count=document.page_count,
            pdf_metadata=dict(document.metadata or {}),
        )
    finally:
        document.close()

    logger.info("Loaded PDF | path=%s | pages=%s", file_path, metadata.get("page_count"))

    return LoadedContent(
        content_type=ContentType.PDF,
        source=file_path,
        text="\n\n".join(page_texts),
        metadata=metadata,
    )


# ----------------------------------------------------------------------
# Image loader (OCR)
# ----------------------------------------------------------------------

_ocr_reader_cache: dict[tuple[str, ...], EasyOCRReader] = {}


def _get_ocr_reader(languages: tuple[str, ...] = ("en",)) -> EasyOCRReader:
    """Retrieve (or lazily create) a cached EasyOCR reader instance.

    Args:
        languages: Languages the OCR reader should support. Defaults to
            ``("en",)``.

    Returns:
        EasyOCRReader: A cached EasyOCR reader for the given languages.
    """
    if languages not in _ocr_reader_cache:
        _ocr_reader_cache[languages] = EasyOCRReader(list(languages), gpu=False)
    return _ocr_reader_cache[languages]


def load_image(file_path: str, languages: tuple[str, ...] = ("en",)) -> LoadedContent:
    """Load an image and extract any text it contains via OCR.

    Args:
        file_path: Path to the local image file.
        languages: Languages to use for OCR recognition. Defaults to
            ``("en",)``.

    Returns:
        LoadedContent: The OCR-extracted text and image metadata,
            including per-detection confidence scores.

    Raises:
        FileNotFoundError: If the file does not exist.
        RuntimeError: If OCR processing fails.
    """
    metadata = extract_file_metadata(file_path)

    try:
        reader = _get_ocr_reader(languages)
        results = reader.readtext(file_path, detail=1)
    except Exception as exc:
        raise RuntimeError(f"OCR processing failed for: {file_path}") from exc

    text_segments = [str(detection[1]) for detection in results]
    confidences = [float(detection[2]) for detection in results]

    metadata.update(
        ocr_languages=list(languages),
        ocr_detection_count=len(results),
        ocr_average_confidence=(sum(confidences) / len(confidences)) if confidences else 0.0,
    )

    logger.info("Loaded image via OCR | path=%s | detections=%s", file_path, len(results))

    return LoadedContent(
        content_type=ContentType.IMAGE,
        source=file_path,
        text="\n".join(text_segments),
        metadata=metadata,
    )


# ----------------------------------------------------------------------
# Web page loader
# ----------------------------------------------------------------------


async def load_web_page(
    url: str,
    timeout_seconds: float = 30.0,
    user_agent: str = "TrustLensAI/1.0",
) -> LoadedContent:
    """Fetch and extract readable text content from a web page.

    Args:
        url: The URL of the web page to load.
        timeout_seconds: Maximum time to wait for the HTTP response.
            Defaults to 30 seconds.
        user_agent: The User-Agent header sent with the request.
            Defaults to ``"TrustLensAI/1.0"``.

    Returns:
        LoadedContent: The extracted page text and page metadata (title,
            status code, content type, response headers).

    Raises:
        httpx.HTTPError: If the request fails or returns an error
            status.
    """
    async with httpx.AsyncClient(
        timeout=timeout_seconds, follow_redirects=True, headers={"User-Agent": user_agent}
    ) as client:
        response = await client.get(url)
        response.raise_for_status()

    soup = BeautifulSoup(response.text, "html.parser")

    for tag in soup(["script", "style", "noscript"]):
        tag.decompose()

    title = soup.title.get_text(strip=True) if soup.title else None
    body_text = soup.get_text(separator="\n", strip=True)

    metadata = {
        "url": str(response.url),
        "status_code": response.status_code,
        "content_type": response.headers.get("content-type"),
        "title": title,
        "content_length_bytes": len(response.content),
    }

    logger.info("Loaded web page | url=%s | status=%s", url, response.status_code)

    return LoadedContent(
        content_type=ContentType.WEB_PAGE,
        source=url,
        text=body_text,
        metadata=metadata,
    )


# ----------------------------------------------------------------------
# Audio loader (speech transcription)
# ----------------------------------------------------------------------

_whisper_model_cache: dict[str, Any] = {}


def _get_whisper_model(model_name: str = "base") -> Any:
    """Retrieve (or lazily create) a cached Whisper model instance.

    Args:
        model_name: Name of the Whisper model to load (e.g. ``"base"``,
            ``"small"``). Defaults to ``"base"``.

    Returns:
        Any: The loaded Whisper model instance.
    """
    if model_name not in _whisper_model_cache:
        _whisper_model_cache[model_name] = whisper.load_model(model_name)
    return _whisper_model_cache[model_name]


def load_audio(file_path: str, model_name: str = "base") -> LoadedContent:
    """Load an audio file and transcribe its speech content using
    Whisper.

    Args:
        file_path: Path to the local audio file.
        model_name: Name of the Whisper model to use for transcription.
            Defaults to ``"base"``.

    Returns:
        LoadedContent: The transcribed text and audio metadata,
            including detected language and segment count.

    Raises:
        FileNotFoundError: If the file does not exist.
        RuntimeError: If transcription fails.
    """
    metadata = extract_file_metadata(file_path)

    try:
        model = _get_whisper_model(model_name)
        result = model.transcribe(file_path)
    except Exception as exc:
        raise RuntimeError(f"Audio transcription failed for: {file_path}") from exc

    metadata.update(
        whisper_model=model_name,
        detected_language=result.get("language"),
        segment_count=len(result.get("segments", [])),
    )

    logger.info("Loaded audio | path=%s | language=%s", file_path, metadata.get("detected_language"))

    return LoadedContent(
        content_type=ContentType.AUDIO,
        source=file_path,
        text=str(result.get("text", "")).strip(),
        metadata=metadata,
    )


# ----------------------------------------------------------------------
# Video loader (speech transcription)
# ----------------------------------------------------------------------


def load_video(file_path: str, model_name: str = "base") -> LoadedContent:
    """Load a video file and transcribe its audio track using Whisper.

    Whisper natively supports extracting and decoding the audio track
    from common video containers, so no separate demuxing step is
    required.

    Args:
        file_path: Path to the local video file.
        model_name: Name of the Whisper model to use for transcription.
            Defaults to ``"base"``.

    Returns:
        LoadedContent: The transcribed text and video metadata,
            including detected language and segment count.

    Raises:
        FileNotFoundError: If the file does not exist.
        RuntimeError: If transcription fails.
    """
    metadata = extract_file_metadata(file_path)

    try:
        model = _get_whisper_model(model_name)
        result = model.transcribe(file_path)
    except Exception as exc:
        raise RuntimeError(f"Video transcription failed for: {file_path}") from exc

    metadata.update(
        whisper_model=model_name,
        detected_language=result.get("language"),
        segment_count=len(result.get("segments", [])),
    )

    logger.info("Loaded video | path=%s | language=%s", file_path, metadata.get("detected_language"))

    return LoadedContent(
        content_type=ContentType.VIDEO,
        source=file_path,
        text=str(result.get("text", "")).strip(),
        metadata=metadata,
    )


# ----------------------------------------------------------------------
# Unified dispatch
# ----------------------------------------------------------------------


async def load_content(source: str, **options: Any) -> LoadedContent:
    """Load content from any supported source, dispatching to the
    appropriate loader based on detected content type.

    Args:
        source: A local file path or a URL.
        **options: Additional keyword arguments forwarded to the
            underlying loader (e.g. ``languages`` for images,
            ``model_name`` for audio/video, ``timeout_seconds`` for web
            pages).

    Returns:
        LoadedContent: The unified, loaded content object.

    Raises:
        ValueError: If the content type cannot be determined or is
            unsupported.
    """
    content_type = detect_content_type(source)

    if content_type == ContentType.WEB_PAGE:
        return await load_web_page(source, **options)
    if content_type == ContentType.PDF:
        return load_pdf(source)
    if content_type == ContentType.IMAGE:
        return load_image(source, **options)
    if content_type == ContentType.AUDIO:
        return load_audio(source, **options)
    if content_type == ContentType.VIDEO:
        return load_video(source, **options)
    if content_type == ContentType.TEXT:
        return load_local_file(source, **options)

    raise ValueError(f"Unsupported or undetected content type for source: {source}")