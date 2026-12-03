from datetime import datetime
from enum import StrEnum

from pgvector.sqlalchemy import Vector
from sqlalchemy import (
    JSON,
    Boolean,
    DateTime,
    Enum,
    ForeignKey,
    Index,
    String,
    Text,
    UniqueConstraint,
    false,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .config import get_settings
from .db import Base

EMBEDDING_DIM = get_settings().embedding_dimensions


class TicketStatus(StrEnum):
    NEW = "new"
    TRIAGED = "triaged"
    AWAITING_REVIEW = "awaiting_review"
    APPROVED = "approved"
    REJECTED = "rejected"
    SENT = "sent"
    RESOLVED = "resolved"


class AuditAction(StrEnum):
    CREATED = "created"
    TRIAGED = "triaged"
    DRAFT_EDITED = "draft_edited"
    STATUS_CHANGED = "status_changed"
    APPROVED = "approved"
    REJECTED = "rejected"


class Priority(StrEnum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    URGENT = "urgent"


class KnowledgeStatus(StrEnum):
    PENDING = "pending"
    APPROVED = "approved"
    REJECTED = "rejected"


class KnowledgeSource(StrEnum):
    MANUAL = "manual"
    PDF = "pdf"
    DOCX = "docx"
    XLSX = "xlsx"
    LINK = "link"


def enum_values(enum_cls: type[StrEnum]) -> list[str]:
    """Store the readable value ('high'), not the member name ('HIGH')."""
    return [member.value for member in enum_cls]


class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(primary_key=True)
    email: Mapped[str] = mapped_column(String(255), unique=True, index=True)
    hashed_password: Mapped[str] = mapped_column(String(255))
    is_admin: Mapped[bool] = mapped_column(
        Boolean, default=False, server_default=false(), nullable=False
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )

    tickets: Mapped[list[Ticket]] = relationship(
        back_populates="owner", cascade="all, delete-orphan"
    )
    knowledge_documents: Mapped[list[KnowledgeDocument]] = relationship(
        back_populates="owner", cascade="all, delete-orphan"
    )


class Ticket(Base):
    __tablename__ = "tickets"
    __table_args__ = (
        # A provider message id is unique per inbox, so webhook retries dedupe.
        UniqueConstraint(
            "owner_id", "external_id", name="uq_tickets_owner_external_id"
        ),
        # The inbox and dashboard always filter by owner, often by status too.
        Index("ix_tickets_owner_status", "owner_id", "status"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    owner_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    customer_email: Mapped[str] = mapped_column(String(255), index=True)
    subject: Mapped[str] = mapped_column(String(200))
    body: Mapped[str] = mapped_column(Text)
    status: Mapped[TicketStatus] = mapped_column(
        Enum(
            TicketStatus,
            name="ticket_status",
            native_enum=False,
            values_callable=enum_values,
        ),
        default=TicketStatus.NEW,
        index=True,
    )
    # Filled in by Gemini on Day 3; None until then.
    priority: Mapped[Priority | None] = mapped_column(
        Enum(
            Priority,
            name="priority",
            native_enum=False,
            values_callable=enum_values,
        ),
        nullable=True,
        index=True,
    )
    category: Mapped[str | None] = mapped_column(String(50), nullable=True)
    sentiment: Mapped[str | None] = mapped_column(String(20), nullable=True)
    draft_reply: Mapped[str | None] = mapped_column(Text, nullable=True)
    # True when a human changed the AI draft before approving it.
    draft_edited: Mapped[bool] = mapped_column(
        Boolean, default=False, server_default=false(), nullable=False
    )
    source_ids: Mapped[list[int] | None] = mapped_column(JSON, nullable=True)
    # Set only by the inbound webhook; copies the provider's message id.
    external_id: Mapped[str | None] = mapped_column(String(200), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )
    approved_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )

    owner: Mapped[User] = relationship(back_populates="tickets")
    events: Mapped[list[AuditEvent]] = relationship(
        back_populates="ticket", cascade="all, delete-orphan"
    )


class AuditEvent(Base):
    """Immutable-looking record of who changed a ticket and why.

    ``actor_email`` is a snapshot: an audit trail should not silently change
    when a user later edits their profile.
    """

    __tablename__ = "audit_events"

    id: Mapped[int] = mapped_column(primary_key=True)
    ticket_id: Mapped[int] = mapped_column(
        ForeignKey("tickets.id", ondelete="CASCADE"), index=True
    )
    actor_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True
    )
    actor_email: Mapped[str] = mapped_column(String(255))
    action: Mapped[AuditAction] = mapped_column(
        Enum(
            AuditAction,
            name="audit_action",
            native_enum=False,
            values_callable=enum_values,
        ),
        index=True,
    )
    detail: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )

    ticket: Mapped[Ticket] = relationship(back_populates="events")


class KnowledgeDocument(Base):
    __tablename__ = "knowledge_documents"

    id: Mapped[int] = mapped_column(primary_key=True)
    owner_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    title: Mapped[str] = mapped_column(String(200))
    content: Mapped[str] = mapped_column(Text)
    embedding: Mapped[list[float] | None] = mapped_column(Vector(EMBEDDING_DIM), nullable=True)
    status: Mapped[KnowledgeStatus] = mapped_column(
        Enum(
            KnowledgeStatus,
            name="knowledge_status",
            native_enum=False,
            values_callable=enum_values,
        ),
        default=KnowledgeStatus.PENDING,
        server_default=KnowledgeStatus.PENDING.value,
        index=True,
    )
    source_type: Mapped[KnowledgeSource] = mapped_column(
        Enum(
            KnowledgeSource,
            name="knowledge_source",
            native_enum=False,
            values_callable=enum_values,
        ),
        default=KnowledgeSource.MANUAL,
        server_default=KnowledgeSource.MANUAL.value,
    )
    source_url: Mapped[str | None] = mapped_column(String(2048), nullable=True)
    source_filename: Mapped[str | None] = mapped_column(String(255), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )

    owner: Mapped[User] = relationship(back_populates="knowledge_documents")

    @property
    def owner_email(self) -> str:
        """Schema convenience: the submitter's email, not another user object."""
        return self.owner.email
