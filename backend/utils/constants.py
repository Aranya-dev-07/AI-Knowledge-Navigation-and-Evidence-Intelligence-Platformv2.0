"""Global constants and reusable enums.

Centralizes API metadata, HTTP status codes, user roles, supported file
and MIME types, content/verification classifications, logging
constants, and general application limits used throughout the backend.
"""

from enum import IntEnum, StrEnum

# ----------------------------------------------------------------------
# API constants
# ----------------------------------------------------------------------

API_TITLE: str = "TrustLens AI API"
API_DESCRIPTION: str = (
    "AI-powered research, verification, and knowledge intelligence platform"
)
API_V1_PREFIX: str = "/api/v1"
API_DOCS_URL: str = "/docs"
API_REDOC_URL: str = "/redoc"
API_OPENAPI_URL: str = "/openapi.json"


# ----------------------------------------------------------------------
# HTTP status constants
# ----------------------------------------------------------------------


class HTTPStatus(IntEnum):
    """Common HTTP status codes used across API responses."""

    OK = 200
    CREATED = 201
    NO_CONTENT = 204
    BAD_REQUEST = 400
    UNAUTHORIZED = 401
    FORBIDDEN = 403
    NOT_FOUND = 404
    CONFLICT = 409
    UNPROCESSABLE_ENTITY = 422
    TOO_MANY_REQUESTS = 429
    INTERNAL_SERVER_ERROR = 500
    BAD_GATEWAY = 502
    SERVICE_UNAVAILABLE = 503


# ----------------------------------------------------------------------
# User roles
# ----------------------------------------------------------------------


class UserRole(StrEnum):
    """Roles a user account may hold within the platform."""

    USER = "user"
    RESEARCHER = "researcher"
    MODERATOR = "moderator"
    ADMIN = "admin"


# ----------------------------------------------------------------------
# Supported file types
# ----------------------------------------------------------------------


class SupportedFileType(StrEnum):
    """File type categories accepted for content ingestion."""

    PDF = "pdf"
    DOCX = "docx"
    TXT = "txt"
    IMAGE = "image"
    AUDIO = "audio"
    VIDEO = "video"


SUPPORTED_FILE_EXTENSIONS: tuple[str, ...] = (
    ".pdf",
    ".docx",
    ".txt",
    ".png",
    ".jpg",
    ".jpeg",
    ".webp",
    ".mp3",
    ".wav",
    ".m4a",
    ".mp4",
    ".mov",
)


# ----------------------------------------------------------------------
# Supported MIME types
# ----------------------------------------------------------------------


class SupportedMimeType(StrEnum):
    """MIME types accepted for uploaded content."""

    PDF = "application/pdf"
    DOCX = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
    TXT = "text/plain"
    PNG = "image/png"
    JPEG = "image/jpeg"
    WEBP = "image/webp"
    MP3 = "audio/mpeg"
    WAV = "audio/wav"
    MP4 = "video/mp4"
    QUICKTIME = "video/quicktime"


# ----------------------------------------------------------------------
# Research content types
# ----------------------------------------------------------------------


class ResearchContentType(StrEnum):
    """Type of content being submitted for research/analysis."""

    URL = "url"
    DOCUMENT = "document"
    IMAGE = "image"
    AUDIO = "audio"
    VIDEO = "video"
    RAW_TEXT = "raw_text"


# ----------------------------------------------------------------------
# Verification status
# ----------------------------------------------------------------------


class VerificationStatus(StrEnum):
    """Lifecycle status of a claim's verification process."""

    PENDING = "pending"
    IN_PROGRESS = "in_progress"
    VERIFIED = "verified"
    DISPUTED = "disputed"
    FAILED = "failed"


class VerificationVerdictLabel(StrEnum):
    """Human-facing verdict labels produced by the verification engine."""

    TRUE = "true"
    FALSE = "false"
    PARTIALLY_TRUE = "partially_true"
    UNVERIFIED = "unverified"
    MISLEADING = "misleading"


# ----------------------------------------------------------------------
# Evidence source types
# ----------------------------------------------------------------------


class EvidenceSourceType(StrEnum):
    """Repository or provider an evidence item was retrieved from."""

    CROSSREF = "crossref"
    SEMANTIC_SCHOLAR = "semantic_scholar"
    ARXIV = "arxiv"
    WIKIPEDIA = "wikipedia"
    WEB = "web"
    USER_PROVIDED = "user_provided"


class EvidenceStanceLabel(StrEnum):
    """Stance of an evidence item relative to the claim it supports or
    contradicts.
    """

    SUPPORTING = "supporting"
    CONTRADICTING = "contradicting"
    NEUTRAL = "neutral"


# ----------------------------------------------------------------------
# Logging constants
# ----------------------------------------------------------------------


class LogChannel(StrEnum):
    """Named logging channels used across the application."""

    API = "trustlens.api"
    ENGINE = "trustlens.engine"
    DATABASE = "trustlens.database"
    SECURITY = "trustlens.security"
    SYSTEM = "trustlens.system"


LOG_DATE_FORMAT: str = "%Y-%m-%d %H:%M:%S"
LOG_FORMAT: str = "%(asctime)s | %(levelname)-8s | %(name)s | %(message)s"


# ----------------------------------------------------------------------
# Application limits
# ----------------------------------------------------------------------

DEFAULT_PAGE_LIMIT: int = 20
MAX_PAGE_LIMIT: int = 100
MIN_PAGE_LIMIT: int = 1

MAX_UPLOAD_SIZE_MB: int = 25
MAX_BATCH_VERIFICATION_SIZE: int = 100
MAX_CLAIM_TEXT_LENGTH: int = 2000
MAX_RESEARCH_TITLE_LENGTH: int = 255
MAX_RESEARCH_DESCRIPTION_LENGTH: int = 2000

MIN_PASSWORD_LENGTH: int = 8
MAX_PASSWORD_LENGTH: int = 128
MIN_USERNAME_LENGTH: int = 3
MAX_USERNAME_LENGTH: int = 50

DEFAULT_HTTP_TIMEOUT_SECONDS: int = 30
DEFAULT_HTTP_MAX_RETRIES: int = 3


# ----------------------------------------------------------------------
# Common enums
# ----------------------------------------------------------------------


class SortOrder(StrEnum):
    """Sort direction for list/query endpoints."""

    ASC = "asc"
    DESC = "desc"


class ExportFormat(StrEnum):
    """Supported export formats for verification reports."""

    PDF = "pdf"
    JSON = "json"
    CSV = "csv"


class Environment(StrEnum):
    """Deployment environment identifiers."""

    DEVELOPMENT = "development"
    STAGING = "staging"
    PRODUCTION = "production"