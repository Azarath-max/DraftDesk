from datetime import UTC, datetime

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import ValidationError
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from . import models, schemas
from .ai import AIServiceError, GeminiClient, build_triage_prompt, get_gemini_client
from .db import get_db
from .deps import get_current_user, get_current_admin
from .routing import (
    can_approve,
    can_edit_draft,
    can_reject,
    can_transition,
    can_triage,
    decide_status,
    escalate_priority,
    valid_citation_ids,
)

router = APIRouter(prefix="/api/v1/tickets", tags=["tickets"])


def get_owned_ticket(db: Session, ticket_id: int, owner_id: int) -> models.Ticket:
    """Ownership is part of the lookup, so other users' tickets look absent."""
    ticket = db.scalar(
        select(models.Ticket).where(
            models.Ticket.id == ticket_id, models.Ticket.owner_id == owner_id
        )
    )
    if ticket is None:
        raise HTTPException(status_code=404, detail="Ticket not found")
    return ticket


def record_event(
    db: Session,
    ticket: models.Ticket,
    current_user: models.User,
    action: models.AuditAction,
    detail: str | None = None,
) -> None:
    """Append to the audit trail in the same transaction as the state change."""
    db.add(
        models.AuditEvent(
            ticket_id=ticket.id,
            actor_id=current_user.id,
            actor_email=current_user.email,
            action=action,
            detail=detail,
        )
    )


@router.post(
    "",
    response_model=schemas.TicketRead,
    status_code=status.HTTP_201_CREATED,
)
def create_ticket(
    payload: schemas.TicketCreate,
    db: Session = Depends(get_db),
    current_user: models.User = Depends(get_current_user),
):
    ticket = models.Ticket(
        owner_id=current_user.id,
        customer_email=payload.customer_email.lower(),
        subject=payload.subject,
        body=payload.body,
    )
    db.add(ticket)
    db.flush()  # Need the generated id before writing the first audit event.
    record_event(db, ticket, current_user, models.AuditAction.CREATED, "Ticket opened")
    db.commit()
    db.refresh(ticket)
    return ticket


@router.get("", response_model=schemas.Paginated[schemas.TicketRead])
def list_tickets(
    skip: int = Query(0, ge=0),
    limit: int = Query(20, ge=1, le=100),
    status: models.TicketStatus | None = None,
    priority: models.Priority | None = None,
    q: str | None = Query(None, min_length=1),
    db: Session = Depends(get_db),
    current_user: models.User = Depends(get_current_user),
):
    filters = [models.Ticket.owner_id == current_user.id]
    if status is not None:
        filters.append(models.Ticket.status == status)
    if priority is not None:
        filters.append(models.Ticket.priority == priority)
    if q is not None:
        pattern = f"%{q}%"
        filters.append(
            or_(
                models.Ticket.subject.ilike(pattern),
                models.Ticket.customer_email.ilike(pattern),
            )
        )

    total = db.scalar(
        select(func.count()).select_from(models.Ticket).where(*filters)
    ) or 0
    tickets = db.scalars(
        select(models.Ticket)
        .where(*filters)
        .order_by(models.Ticket.created_at.desc(), models.Ticket.id.desc())
        .offset(skip)
        .limit(limit)
    ).all()
    return schemas.Paginated(items=tickets, total=total, skip=skip, limit=limit)


@router.get("/{ticket_id}", response_model=schemas.TicketRead)
def get_ticket(
    ticket_id: int,
    db: Session = Depends(get_db),
    current_user: models.User = Depends(get_current_user),
):
    return get_owned_ticket(db, ticket_id, current_user.id)


@router.get("/{ticket_id}/events", response_model=list[schemas.AuditEventRead])
def list_ticket_events(
    ticket_id: int,
    db: Session = Depends(get_db),
    current_user: models.User = Depends(get_current_user),
):
    ticket = get_owned_ticket(db, ticket_id, current_user.id)
    return db.scalars(
        select(models.AuditEvent)
        .where(models.AuditEvent.ticket_id == ticket.id)
        .order_by(models.AuditEvent.created_at.desc(), models.AuditEvent.id.desc())
    ).all()


@router.patch("/{ticket_id}", response_model=schemas.TicketRead)
def update_ticket_status(
    ticket_id: int,
    payload: schemas.TicketStatusUpdate,
    db: Session = Depends(get_db),
    current_user: models.User = Depends(get_current_user),
):
    ticket = get_owned_ticket(db, ticket_id, current_user.id)
    target = payload.status
    if target == ticket.status:
        return ticket
    if not can_transition(ticket.status, target):
        raise HTTPException(
            status_code=409,
            detail=f"Cannot change status from {ticket.status.value} to {target.value}",
        )

    previous = ticket.status
    ticket.status = target
    record_event(
        db,
        ticket,
        current_user,
        models.AuditAction.STATUS_CHANGED,
        f"{previous.value} -> {target.value}",
    )
    db.commit()
    db.refresh(ticket)
    return ticket


@router.patch("/{ticket_id}/draft", response_model=schemas.TicketRead)
def edit_draft(
    ticket_id: int,
    payload: schemas.DraftEdit,
    db: Session = Depends(get_db),
    current_user: models.User = Depends(get_current_user),
):
    """Let a human fix the AI draft before approving. Never sends anything."""
    ticket = get_owned_ticket(db, ticket_id, current_user.id)
    if not can_edit_draft(ticket.status, ticket.draft_reply):
        raise HTTPException(
            status_code=409,
            detail="Only a draft awaiting review can be edited",
        )

    text = payload.draft_reply.strip()
    if text == (ticket.draft_reply or "").strip():
        return ticket

    ticket.draft_reply = text
    ticket.draft_edited = True
    # Deliberately no draft text in the audit detail: it can contain PII.
    record_event(
        db,
        ticket,
        current_user,
        models.AuditAction.DRAFT_EDITED,
        "Agent edited the AI draft",
    )
    db.commit()
    db.refresh(ticket)
    return ticket


@router.post("/{ticket_id}/approve", response_model=schemas.TicketRead)
def approve_ticket(
    ticket_id: int,
    db: Session = Depends(get_db),
    current_user: models.User = Depends(get_current_user),
):
    """The human gate: AI drafts here, but a person moves it forward."""
    ticket = get_owned_ticket(db, ticket_id, current_user.id)
    if not can_approve(ticket.status, ticket.draft_reply):
        raise HTTPException(
            status_code=409,
            detail="Only an existing draft awaiting review can be approved",
        )

    ticket.status = models.TicketStatus.APPROVED
    ticket.approved_at = datetime.now(UTC)
    record_event(
        db, ticket, current_user, models.AuditAction.APPROVED, "Draft approved by agent"
    )
    db.commit()
    db.refresh(ticket)
    return ticket


@router.post("/{ticket_id}/reject", response_model=schemas.TicketRead)
def reject_ticket(
    ticket_id: int,
    payload: schemas.RejectRequest,
    db: Session = Depends(get_db),
    current_user: models.User = Depends(get_current_user),
):
    """Return a draft for revision. Nothing is sent on rejection."""
    ticket = get_owned_ticket(db, ticket_id, current_user.id)
    if not can_reject(ticket.status):
        raise HTTPException(
            status_code=409, detail="Only a draft awaiting review can be rejected"
        )

    reason = payload.reason.strip() if payload.reason else ""
    ticket.status = models.TicketStatus.REJECTED
    record_event(
        db,
        ticket,
        current_user,
        models.AuditAction.REJECTED,
        reason or "Draft returned for revision",
    )
    db.commit()
    db.refresh(ticket)
    return ticket


@router.delete("/{ticket_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_ticket(
    ticket_id: int,
    db: Session = Depends(get_db),
    current_user: models.User = Depends(get_current_user),
):
    ticket = get_owned_ticket(db, ticket_id, current_user.id)
    db.delete(ticket)  # Audit events cascade with the ticket.
    db.commit()


@router.post("/{ticket_id}/triage", response_model=schemas.TicketRead)
def triage_ticket(
    ticket_id: int,
    db: Session = Depends(get_db),
    current_user: models.User = Depends(get_current_user),
    ai: GeminiClient = Depends(get_gemini_client),
):
    """Gemini classifies and drafts; plain code decides status and priority."""
    ticket = get_owned_ticket(db, ticket_id, current_user.id)
    if not can_triage(ticket.status):
        raise HTTPException(
            status_code=409,
            detail=f"Cannot triage a ticket with status {ticket.status.value}",
        )

    message = f"{ticket.subject}\n{ticket.body}"
    try:
        query_vector = ai.embed(message, "RETRIEVAL_QUERY")
        documents = db.scalars(
            select(models.KnowledgeDocument)
            .where(models.KnowledgeDocument.owner_id == current_user.id)
            .order_by(models.KnowledgeDocument.embedding.cosine_distance(query_vector))
            .limit(3)
        ).all()
        excerpts = "\n".join(
            f"[{doc.id}] {doc.title}: {doc.content}" for doc in documents
        )
        result = schemas.TriageOutput.model_validate(
            ai.generate_json(build_triage_prompt(message, excerpts))
        )
    except AIServiceError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    except ValidationError as exc:
        raise HTTPException(status_code=502, detail="AI returned an unexpected shape") from exc

    retrieved_ids = {doc.id for doc in documents}
    if not valid_citation_ids(result.source_ids, retrieved_ids):
        raise HTTPException(status_code=502, detail="AI cited unknown sources")

    ticket.priority = escalate_priority(result.priority, message)
    ticket.category = result.category
    ticket.sentiment = result.sentiment
    ticket.draft_reply = result.draft_reply
    ticket.draft_edited = False
    ticket.source_ids = result.source_ids
    ticket.status = decide_status()
    sources = ", ".join(map(str, result.source_ids)) or "none"
    record_event(
        db,
        ticket,
        current_user,
        models.AuditAction.TRIAGED,
        f"priority={ticket.priority.value}; sources={sources}",
    )
    db.commit()
    db.refresh(ticket)
    return ticket


@router.get("/{user_id}/performance", response_model=schemas.Paginated[schemas.TicketRead])
def user_performance(
    user_id: int,
    db: Session = Depends(get_db),
    current_user: models.User = Depends(get_current_user),
):
    """Get performance stats for a user.
    Admin can see any user's stats; regular users can only see own.
    Returns ticket counts and audit event breakdowns.
    """
    from .models import AuditEvent, AuditAction
    
    # Admin check: any user's stats, or own stats only
    if not current_user.is_admin and current_user.id != user_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Admin privileges required to view other users' performance",
        )
    
    # Count tickets owned by this user
    from sqlalchemy import select
    tickets = db.scalars(
        select(models.Ticket).where(models.Ticket.owner_id == user_id)
    ).all()
    total_tickets = len(tickets)
    
    # Count audit events by action type
    from sqlalchemy import func
    event_rows = db.scalars(
        select(models.AuditEvent.action, func.count(AuditEvent.id))
        .where(models.AuditEvent.actor_id == user_id)
        .group_by(models.AuditEvent.action)
    ).all()
    
    by_action = {}
    for action, count in event_rows:
        by_action[action.value] = count
    
    # Count tickets by status
    status_rows = db.scalars(
        select(models.Ticket.status, func.count(models.Ticket.id))
        .where(models.Ticket.owner_id == user_id)
        .group_by(models.Ticket.status)
    ).all()
    by_status = {row[0].value: row[1] for row in status_rows}
    
    # Return as a paginated response with stats embedded
    item = schemas.TicketRead(
        id=user_id,
        owner_id=user_id,
        customer_email='',
        subject='Performance Stats',
        body='',
        status=models.TicketStatus.NEW,
        priority=None,
        category=None,
        sentiment=None,
        draft_reply=None,
        draft_edited=False,
        source_ids=None,
        external_id=None,
        created_at=None,
        updated_at=None,
        approved_at=None,
        total_tickets=total_tickets,
        by_action=by_action,
        by_status=by_status,
    )
    
    return schemas.Paginated(items=[item], total=1, skip=0, limit=1)

