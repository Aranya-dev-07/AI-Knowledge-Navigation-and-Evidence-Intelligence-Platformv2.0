"""SQLAlchemy ORM models.

Defines the core persistence models for TrustLens AI: users, research
projects (sessions), ingested content sources, extracted claims,
gathered evidence, and verification reports.
"""

import uuid
from datetime import datetime
from enum import StrEnum

from sqlalchemy import (
    Boolean,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy.types import TypeDecorator, CHAR

from database.database import Base


class GUID(TypeDecorator):
    """Platform-independent UUID column type.

    Uses PostgreSQL's native ``UUID`` type when available, and falls
    back to a 36-character ``CHAR`` column (storing the canonical
    string representation) on other backends such as SQLite.
    """

    impl = CHAR
    cache_ok = True

    def load_dialect_impl(self, dialect):
        """Select the underlying column implementation per dialect."""
        if dialect.name == "postgresql":
            return dialect.type_descriptor(PG_UUID(as_uuid=True))
        return dialect.type_descriptor(CHAR(36))

    def process_bind_param(self, value, dialect):
        """Convert a Python UUID into the value stored in the database."""
        if value is None:
            return value
        if dialect.name == "postgresql":
            return str(value)
        if not isinstance(value, uuid.UUID):
            return str(uuid.UUID(str(value)))
        return str(value)

    def process_result_value(self, value, dialect):
        """Convert a stored database value back into a Python UUID."""
        if value is None:
            return value
        if isinstance(value, uuid.UUID):
            return value
        return uuid.UUID(str(value))


def _uuid_pk() -> Mapped[uuid.UUID]:
    """Build a UUID primary key column with a default generator.

    Returns:
        Mapped[uuid.UUID]: A mapped UUID primary key column.
    """
    return mapped_column(GUID(), primary_key=True, default=uuid.uuid4)


class TimestampMixin:
    """Mixin providing standardized ``created_at`` / ``updated_at``
    timestamp columns.
    """

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )


# ----------------------------------------------------------------------
# Enumerations
# ----------------------------------------------------------------------


class ResearchStatus(StrEnum):
    """Lifecycle status of a research project/session."""

    PENDING = "pending"
    PROCESSING = "processing"
    COMPLETED = "completed"
    FAILED = "failed"


class SourceType(StrEnum):
    """Type of an ingested content source."""

    URL = "url"
    DOCUMENT = "document"
    IMAGE = "image"
    AUDIO = "audio"
    VIDEO = "video"
    TEXT = "text"


class ClaimStatus(StrEnum):
    """Verification lifecycle status of an extracted claim."""

    UNVERIFIED = "unverified"
    VERIFYING = "verifying"
    VERIFIED = "verified"
    DISPUTED = "disputed"


class EvidenceStance(StrEnum):
    """Stance of a piece of evidence relative to its associated claim."""

    SUPPORTING = "supporting"
    CONTRADICTING = "contradicting"
    NEUTRAL = "neutral"


class VerificationVerdict(StrEnum):
    """Final verdict produced by the verification engine."""

    TRUE = "true"
    FALSE = "false"
    PARTIALLY_TRUE = "partially_true"
    UNVERIFIED = "unverified"
    MISLEADING = "misleading"


# ----------------------------------------------------------------------
# User
# ----------------------------------------------------------------------


class User(TimestampMixin, Base):
    """A registered TrustLens AI user account."""

    __tablename__ = "users"
    __table_args__ = (
        UniqueConstraint("email", name="uq_users_email"),
        UniqueConstraint("username", name="uq_users_username"),
        Index("ix_users_email", "email"),
    )

    id: Mapped[uuid.UUID] = _uuid_pk()
    email: Mapped[str] = mapped_column(String(255), nullable=False)
    username: Mapped[str] = mapped_column(String(50), nullable=False)
    full_name: Mapped[str | None] = mapped_column(String(150), nullable=True)
    hashed_password: Mapped[str] = mapped_column(String(255), nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    is_verified: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    is_superuser: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)

    research_projects: Mapped[list["ResearchProject"]] = relationship(
        back_populates="owner", cascade="all, delete-orphan"
    )

    def __repr__(self) -> str:
        """Return a debug-friendly representation of the user."""
        return f"<User id={self.id} username={self.username!r}>"


# ----------------------------------------------------------------------
# ResearchProject
# ----------------------------------------------------------------------


class ResearchProject(TimestampMixin, Base):
    """A research session grouping one or more content sources, their
    extracted claims, and resulting verification reports.
    """

    __tablename__ = "research_projects"
    __table_args__ = (
        Index("ix_research_projects_owner_id", "owner_id"),
        Index("ix_research_projects_status", "status"),
    )

    id: Mapped[uuid.UUID] = _uuid_pk()
    owner_id: Mapped[uuid.UUID] = mapped_column(
        GUID(), ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    status: Mapped[ResearchStatus] = mapped_column(
        String(20), default=ResearchStatus.PENDING, nullable=False
    )

    owner: Mapped["User"] = relationship(back_populates="research_projects")
    content_sources: Mapped[list["ContentSource"]] = relationship(
        back_populates="project", cascade="all, delete-orphan"
    )
    claims: Mapped[list["ExtractedClaim"]] = relationship(
        back_populates="project", cascade="all, delete-orphan"
    )
    verification_reports: Mapped[list["VerificationReport"]] = relationship(
        back_populates="project", cascade="all, delete-orphan"
    )

    def __repr__(self) -> str:
        """Return a debug-friendly representation of the project."""
        return f"<ResearchProject id={self.id} title={self.title!r}>"


# ----------------------------------------------------------------------
# ContentSource
# ----------------------------------------------------------------------


class ContentSource(TimestampMixin, Base):
    """A single ingested content source (URL, document, image, etc.)
    belonging to a research project.
    """

    __tablename__ = "content_sources"
    __table_args__ = (
        Index("ix_content_sources_project_id", "project_id"),
        Index("ix_content_sources_source_type", "source_type"),
    )

    id: Mapped[uuid.UUID] = _uuid_pk()
    project_id: Mapped[uuid.UUID] = mapped_column(
        GUID(), ForeignKey("research_projects.id", ondelete="CASCADE"), nullable=False
    )
    source_type: Mapped[SourceType] = mapped_column(String(20), nullable=False)
    original_url: Mapped[str | None] = mapped_column(String(2048), nullable=True)
    file_path: Mapped[str | None] = mapped_column(String(1024), nullable=True)
    raw_text: Mapped[str | None] = mapped_column(Text, nullable=True)
    language: Mapped[str | None] = mapped_column(String(10), nullable=True)
    extracted_metadata: Mapped[str | None] = mapped_column(Text, nullable=True)
    is_processed: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)

    project: Mapped["ResearchProject"] = relationship(back_populates="content_sources")
    claims: Mapped[list["ExtractedClaim"]] = relationship(
        back_populates="source", cascade="all, delete-orphan"
    )

    def __repr__(self) -> str:
        """Return a debug-friendly representation of the content source."""
        return f"<ContentSource id={self.id} type={self.source_type!r}>"


# ----------------------------------------------------------------------
# ExtractedClaim
# ----------------------------------------------------------------------


class ExtractedClaim(TimestampMixin, Base):
    """A discrete factual claim extracted from a content source."""

    __tablename__ = "extracted_claims"
    __table_args__ = (
        Index("ix_extracted_claims_project_id", "project_id"),
        Index("ix_extracted_claims_source_id", "source_id"),
        Index("ix_extracted_claims_status", "status"),
    )

    id: Mapped[uuid.UUID] = _uuid_pk()
    project_id: Mapped[uuid.UUID] = mapped_column(
        GUID(), ForeignKey("research_projects.id", ondelete="CASCADE"), nullable=False
    )
    source_id: Mapped[uuid.UUID] = mapped_column(
        GUID(), ForeignKey("content_sources.id", ondelete="CASCADE"), nullable=False
    )
    claim_text: Mapped[str] = mapped_column(Text, nullable=False)
    context_snippet: Mapped[str | None] = mapped_column(Text, nullable=True)
    topic: Mapped[str | None] = mapped_column(String(150), nullable=True)
    status: Mapped[ClaimStatus] = mapped_column(
        String(20), default=ClaimStatus.UNVERIFIED, nullable=False
    )
    confidence_score: Mapped[float | None] = mapped_column(Float, nullable=True)

    project: Mapped["ResearchProject"] = relationship(back_populates="claims")
    source: Mapped["ContentSource"] = relationship(back_populates="claims")
    evidence_items: Mapped[list["Evidence"]] = relationship(
        back_populates="claim", cascade="all, delete-orphan"
    )
    verification_reports: Mapped[list["VerificationReport"]] = relationship(
        back_populates="claim", cascade="all, delete-orphan"
    )

    def __repr__(self) -> str:
        """Return a debug-friendly representation of the claim."""
        return f"<ExtractedClaim id={self.id} status={self.status!r}>"


# ----------------------------------------------------------------------
# Evidence
# ----------------------------------------------------------------------


class Evidence(TimestampMixin, Base):
    """A retrieved piece of evidence associated with a claim."""

    __tablename__ = "evidence"
    __table_args__ = (
        Index("ix_evidence_claim_id", "claim_id"),
        Index("ix_evidence_stance", "stance"),
    )

    id: Mapped[uuid.UUID] = _uuid_pk()
    claim_id: Mapped[uuid.UUID] = mapped_column(
        GUID(), ForeignKey("extracted_claims.id", ondelete="CASCADE"), nullable=False
    )
    source_name: Mapped[str] = mapped_column(String(255), nullable=False)
    source_url: Mapped[str | None] = mapped_column(String(2048), nullable=True)
    citation: Mapped[str | None] = mapped_column(Text, nullable=True)
    excerpt: Mapped[str | None] = mapped_column(Text, nullable=True)
    stance: Mapped[EvidenceStance] = mapped_column(
        String(20), default=EvidenceStance.NEUTRAL, nullable=False
    )
    credibility_score: Mapped[float | None] = mapped_column(Float, nullable=True)
    relevance_score: Mapped[float | None] = mapped_column(Float, nullable=True)

    claim: Mapped["ExtractedClaim"] = relationship(back_populates="evidence_items")

    def __repr__(self) -> str:
        """Return a debug-friendly representation of the evidence item."""
        return f"<Evidence id={self.id} stance={self.stance!r}>"


# ----------------------------------------------------------------------
# VerificationReport
# ----------------------------------------------------------------------


class VerificationReport(TimestampMixin, Base):
    """The output of the verification engine for a single claim,
    including its verdict, confidence, and explanatory reasoning.
    """

    __tablename__ = "verification_reports"
    __table_args__ = (
        Index("ix_verification_reports_project_id", "project_id"),
        Index("ix_verification_reports_claim_id", "claim_id"),
        Index("ix_verification_reports_verdict", "verdict"),
    )

    id: Mapped[uuid.UUID] = _uuid_pk()
    project_id: Mapped[uuid.UUID] = mapped_column(
        GUID(), ForeignKey("research_projects.id", ondelete="CASCADE"), nullable=False
    )
    claim_id: Mapped[uuid.UUID] = mapped_column(
        GUID(), ForeignKey("extracted_claims.id", ondelete="CASCADE"), nullable=False
    )
    verdict: Mapped[VerificationVerdict] = mapped_column(
        String(20), default=VerificationVerdict.UNVERIFIED, nullable=False
    )
    confidence_score: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    reasoning_summary: Mapped[str | None] = mapped_column(Text, nullable=True)
    evidence_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    is_finalized: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)

    project: Mapped["ResearchProject"] = relationship(back_populates="verification_reports")
    claim: Mapped["ExtractedClaim"] = relationship(back_populates="verification_reports")

    def __repr__(self) -> str:
        """Return a debug-friendly representation of the report."""
        return f"<VerificationReport id={self.id} verdict={self.verdict!r}>"