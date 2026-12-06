from datetime import datetime
from enum import StrEnum

from pydantic import BaseModel, EmailStr, Field, HttpUrl, field_validator

from .models import (
    AuditAction,
    KnowledgeSource,
    KnowledgeStatus,
    Priority,
    TicketStatus,
)


class UserCreate(BaseModel):
    """Used for both register and login (email + password)."""

    email: EmailStr
    # bcrypt only considers the first 72 bytes; cap it here (and below, in bytes).
    password: str = Field(min_length=8, max_length=72)

    @field_validator("password")
    @classmethod
    def bcrypt_byte_limit(cls, value: str) -> str:
        if len(value.encode()) > 72:
            raise ValueError("password must be at most 72 bytes")
        return value


class UserRead(BaseModel):
    """Never expose hashed_password in responses."""

    id: int
    email: EmailStr
    is_admin: bool = False

    model_config = {"from_attributes": True}


class Token(BaseModel):
    access_token: str
    token_type: str = "bearer"


class AuthConfig(BaseModel):
    """Public sign-in policy so the UI can show the company-domain hint."""

    email_domain_restriction: bool
    allowed_domains: list[str]


class UserPerformance(BaseModel):
    """Per-account activity counts, derived from tickets and audit events."""

    user_id: int
    email: EmailStr
    is_admin: bool
    total_tickets: int
    by_status: dict[str, int]
    by_action: dict[str, int]


class TicketCreate(BaseModel):
    customer_email: EmailStr
    subject: str = Field(min_length=1, max_length=200)
    body: str = Field(min_length=1, max_length=20000)


class InboundMessage(BaseModel):
    """A message pushed by a trusted channel adapter (email, chat, helpdesk)."""

    owner_email: EmailStr
    external_id: str = Field(min_length=1, max_length=200)
    customer_email: EmailStr
    subject: str = Field(min_length=1, max_length=200)
    body: str = Field(min_length=1, max_length=20000)


class TicketStatusUpdate(BaseModel):
    status: TicketStatus


class DraftEdit(BaseModel):
    """A human correcting the AI draft before it is approved."""

    draft_reply: str = Field(min_length=1, max_length=8000)

    @field_validator("draft_reply")
    @classmethod
    def not_blank(cls, value: str) -> str:
        text = value.strip()
        if not text:
            raise ValueError("draft_reply must not be blank")
        return text


class RejectRequest(BaseModel):
    reason: str | None = Field(default=None, max_length=500)


class TicketRead(BaseModel):
    id: int
    customer_email: EmailStr
    subject: str
    body: str
    status: TicketStatus
    priority: Priority | None = None
    category: str | None = None
    sentiment: str | None = None
    draft_reply: str | None = None
    draft_edited: bool = False
    source_ids: list[int] | None = None
    external_id: str | None = None
    created_at: datetime
    updated_at: datetime
    approved_at: datetime | None = None

    model_config = {"from_attributes": True}


class AuditEventRead(BaseModel):
    id: int
    action: AuditAction
    actor_email: EmailStr
    detail: str | None = None
    created_at: datetime

    model_config = {"from_attributes": True}


class SLAState(StrEnum):
    ON_TRACK = "on_track"
    AT_RISK = "at_risk"
    BREACHED = "breached"
    MET = "met"


class DashboardTicket(BaseModel):
    id: int
    subject: str
    customer_email: EmailStr
    status: TicketStatus
    priority: Priority | None = None
    due_at: datetime
    state: SLAState
    minutes_left: int | None = None


class ApprovalQuality(BaseModel):
    """How often a human approves the AI draft without changing it."""

    approved: int
    edited: int
    unedited_percent: int | None = None


class DashboardRead(BaseModel):
    total_tickets: int
    status_counts: dict[str, int]
    awaiting_review: int
    overdue: int
    at_risk: int
    approved_today: int
    approval_quality: ApprovalQuality
    queue: list[DashboardTicket]


class TriageOutput(BaseModel):
    """Strict contract for Gemini's structured response."""

    priority: Priority
    category: str = Field(min_length=1, max_length=50)
    sentiment: str = Field(min_length=1, max_length=20)
    draft_reply: str = Field(min_length=1, max_length=8000)
    source_ids: list[int]


class KnowledgeCreate(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    content: str = Field(min_length=1)


class KnowledgeUpdate(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=200)
    content: str | None = Field(default=None, min_length=1)


class KnowledgeLinkCreate(BaseModel):
    url: HttpUrl
    title: str | None = Field(default=None, min_length=1, max_length=200)


class KnowledgeRead(BaseModel):
    id: int
    title: str
    content: str
    status: KnowledgeStatus
    source_type: KnowledgeSource
    source_url: str | None = None
    source_filename: str | None = None
    owner_email: EmailStr
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


class Paginated[T](BaseModel):
    """One response shape for every list endpoint."""

    items: list[T]
    total: int
    skip: int
    limit: int
