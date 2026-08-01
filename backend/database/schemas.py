"""Pydantic v2 schemas for API validation and serialization.

Defines request, response, and update models for authentication, users,
research projects, content sources, extracted claims, evidence, and
verification reports, along with standardized API response envelopes.
"""

import re
from datetime import datetime
from typing import Any, Generic, TypeVar
from uuid import UUID

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator

from database.models import (
    ClaimStatus,
    EvidenceStance,
    ResearchStatus,
    SourceType,
    VerificationVerdict,
)

# ----------------------------------------------------------------------
# Shared mixins / config
# ----------------------------------------------------------------------


class ORMBase(BaseModel):
    """Base schema enabling population of fields from ORM attributes."""

    model_config = ConfigDict(from_attributes=True)


USERNAME_PATTERN = re.compile(r"^[a-zA-Z0-9_.-]{3,50}$")


# ----------------------------------------------------------------------
# Authentication schemas
# ----------------------------------------------------------------------


class UserCreate(BaseModel):
    """Payload for registering a new user account."""

    email: EmailStr
    username: str = Field(..., min_length=3, max_length=50)
    password: str = Field(..., min_length=8, max_length=128)
    full_name: str | None = Field(default=None, max_length=150)

    @field_validator("username")
    @classmethod
    def validate_username(cls, value: str) -> str:
        """Ensure the username only contains allowed characters.

        Args:
            value: The raw username supplied by the client.

        Returns:
            str: The validated username.

        Raises:
            ValueError: If the username contains disallowed characters.
        """
        if not USERNAME_PATTERN.match(value):
            raise ValueError(
                "Username must be 3-50 characters and contain only letters, "
                "numbers, dots, underscores, or hyphens"
            )
        return value

    @field_validator("password")
    @classmethod
    def validate_password_strength(cls, value: str) -> str:
        """Ensure the password meets minimum complexity requirements.

        Args:
            value: The raw password supplied by the client.

        Returns:
            str: The validated password.

        Raises:
            ValueError: If the password does not contain at least one
                letter and one digit.
        """
        if not re.search(r"[A-Za-z]", value) or not re.search(r"\d", value):
            raise ValueError("Password must contain at least one letter and one digit")
        return value


class UserLogin(BaseModel):
    """Payload for authenticating an existing user."""

    identifier: str = Field(..., description="Email address or username", min_length=3)
    password: str = Field(..., min_length=8, max_length=128)


class TokenResponse(BaseModel):
    """Response containing issued JWT access/refresh tokens."""

    access_token: str
    refresh_token: str
    token_type: str = "bearer"
    expires_in: int = Field(..., description="Access token lifetime, in seconds")


class RefreshTokenRequest(BaseModel):
    """Payload for exchanging a refresh token for a new access token."""

    refresh_token: str = Field(..., min_length=10)


# ----------------------------------------------------------------------
# User schemas
# ----------------------------------------------------------------------


class UserResponse(ORMBase):
    """Public representation of a user account."""

    id: UUID
    email: EmailStr
    username: str
    full_name: str | None = None
    is_active: bool
    is_verified: bool
    created_at: datetime


class UserUpdate(BaseModel):
    """Payload for updating an existing user's profile."""

    full_name: str | None = Field(default=None, max_length=150)
    email: EmailStr | None = None
    password: str | None = Field(default=None, min_length=8, max_length=128)


# ----------------------------------------------------------------------
# Content source schemas
# ----------------------------------------------------------------------


class ContentSourceResponse(ORMBase):
    """Representation of an ingested content source."""

    id: UUID
    project_id: UUID
    source_type: SourceType
    original_url: str | None = None
    file_path: str | None = None
    language: str | None = None
    is_processed: bool
    created_at: datetime


class URLAnalysisRequest(BaseModel):
    """Payload for submitting a URL for content analysis."""

    url: str = Field(..., min_length=5, max_length=2048)
    project_title: str | None = Field(default=None, max_length=255)

    @field_validator("url")
    @classmethod
    def validate_url_scheme(cls, value: str) -> str:
        """Ensure the URL uses an http(s) scheme.

        Args:
            value: The raw URL supplied by the client.

        Returns:
            str: The validated URL.

        Raises:
            ValueError: If the URL does not start with ``http://`` or
                ``https://``.
        """
        if not value.startswith(("http://", "https://")):
            raise ValueError("URL must start with http:// or https://")
        return value


# ----------------------------------------------------------------------
# Claim schemas
# ----------------------------------------------------------------------


class ClaimResponse(ORMBase):
    """Representation of a single extracted factual claim."""

    id: UUID
    project_id: UUID
    source_id: UUID
    claim_text: str
    context_snippet: str | None = None
    topic: str | None = None
    status: ClaimStatus
    confidence_score: float | None = None
    created_at: datetime


class ClaimExtractionResponse(BaseModel):
    """Response containing all claims extracted for a research session."""

    project_id: UUID
    claims: list[ClaimResponse]
    total_claims: int


# ----------------------------------------------------------------------
# Evidence schemas
# ----------------------------------------------------------------------


class EvidenceResponse(ORMBase):
    """Representation of a single piece of retrieved evidence."""

    id: UUID
    claim_id: UUID
    source_name: str
    source_url: str | None = None
    citation: str | None = None
    excerpt: str | None = None
    stance: EvidenceStance
    credibility_score: float | None = None
    relevance_score: float | None = None
    created_at: datetime


# ----------------------------------------------------------------------
# Research request/response schemas
# ----------------------------------------------------------------------


class ResearchRequest(BaseModel):
    """Payload for submitting a new research request."""

    title: str = Field(..., min_length=3, max_length=255)
    description: str | None = Field(default=None, max_length=2000)
    raw_text: str | None = Field(default=None, min_length=1)

    @field_validator("raw_text")
    @classmethod
    def validate_raw_text_not_blank(cls, value: str | None) -> str | None:
        """Ensure raw text, if provided, is not only whitespace.

        Args:
            value: The raw text content supplied by the client.

        Returns:
            str | None: The validated, trimmed text, or ``None``.

        Raises:
            ValueError: If the provided text is blank.
        """
        if value is not None and not value.strip():
            raise ValueError("raw_text must not be blank")
        return value


class ResearchResponse(ORMBase):
    """Representation of a research project/session."""

    id: UUID
    owner_id: UUID
    title: str
    description: str | None = None
    status: ResearchStatus
    created_at: datetime
    updated_at: datetime


class ResearchHistoryResponse(ORMBase):
    """Condensed representation of a research session for history
    listings.
    """

    id: UUID
    title: str
    status: ResearchStatus
    created_at: datetime


# ----------------------------------------------------------------------
# Verification report schemas
# ----------------------------------------------------------------------


class VerificationRequest(BaseModel):
    """Payload for verifying a single extracted claim."""

    claim_id: UUID
    force_reverify: bool = Field(
        default=False, description="Re-run verification even if already verified"
    )


class BatchVerificationRequest(BaseModel):
    """Payload for verifying multiple extracted claims in one request."""

    claim_ids: list[UUID] = Field(..., min_length=1, max_length=100)
    force_reverify: bool = False

    @field_validator("claim_ids")
    @classmethod
    def validate_unique_claim_ids(cls, value: list[UUID]) -> list[UUID]:
        """Ensure claim identifiers in the batch are unique.

        Args:
            value: The list of claim IDs submitted for batch
                verification.

        Returns:
            list[UUID]: The validated list of unique claim IDs.

        Raises:
            ValueError: If duplicate claim IDs are present.
        """
        if len(set(value)) != len(value):
            raise ValueError("claim_ids must not contain duplicates")
        return value


class VerificationResponse(ORMBase):
    """Representation of a single claim verification outcome."""

    id: UUID
    claim_id: UUID
    project_id: UUID
    verdict: VerificationVerdict
    confidence_score: float
    reasoning_summary: str | None = None
    evidence_count: int
    is_finalized: bool
    created_at: datetime


class BatchVerificationResponse(BaseModel):
    """Aggregate response for a batch verification request."""

    results: list[VerificationResponse]
    total_processed: int
    total_failed: int = 0


class VerificationReportResponse(ORMBase):
    """Full verification report, including supporting evidence."""

    id: UUID
    project_id: UUID
    claim_id: UUID
    verdict: VerificationVerdict
    confidence_score: float
    reasoning_summary: str | None = None
    evidence_count: int
    is_finalized: bool
    evidence: list[EvidenceResponse] = Field(default_factory=list)
    created_at: datetime
    updated_at: datetime


class VerificationHistoryResponse(ORMBase):
    """Condensed representation of a verification report for history
    listings.
    """

    id: UUID
    claim_id: UUID
    verdict: VerificationVerdict
    confidence_score: float
    created_at: datetime


class ReportExportRequest(BaseModel):
    """Payload specifying export options for a verification report."""

    format: str = Field(..., description="Export format, e.g. 'pdf', 'json', 'csv'")

    @field_validator("format")
    @classmethod
    def validate_format(cls, value: str) -> str:
        """Ensure the requested export format is supported.

        Args:
            value: The raw export format string supplied by the client.

        Returns:
            str: The validated, lower-cased export format.

        Raises:
            ValueError: If the format is not one of the supported
                options.
        """
        normalized = value.strip().lower()
        allowed = {"pdf", "json", "csv"}
        if normalized not in allowed:
            raise ValueError(f"format must be one of {sorted(allowed)}")
        return normalized


# ----------------------------------------------------------------------
# Standard API response schemas
# ----------------------------------------------------------------------

T = TypeVar("T")


class APIResponse(BaseModel, Generic[T]):
    """Generic, standardized API response envelope."""

    success: bool = True
    message: str = "Request completed successfully"
    data: T | None = None
    meta: dict[str, Any] = Field(default_factory=dict)
    timestamp: datetime = Field(default_factory=datetime.utcnow)


class APIErrorResponse(BaseModel):
    """Standardized API error response envelope."""

    success: bool = False
    message: str
    error_code: str = "internal_error"
    details: dict[str, Any] = Field(default_factory=dict)
    timestamp: datetime = Field(default_factory=datetime.utcnow)


class PaginationMeta(BaseModel):
    """Standardized pagination metadata."""

    limit: int = Field(..., ge=1)
    offset: int = Field(..., ge=0)
    total: int = Field(..., ge=0)