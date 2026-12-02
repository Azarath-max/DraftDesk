from datetime import UTC, datetime, time

from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.orm import Session

from . import models, schemas
from .db import get_db
from .deps import get_current_user
from .sla import OPEN_STATUSES, as_utc, evaluate, minutes_until

router = APIRouter(prefix="/api/v1/dashboard", tags=["dashboard"])


@router.get("", response_model=schemas.DashboardRead)
def get_dashboard(
    db: Session = Depends(get_db),
    current_user: models.User = Depends(get_current_user),
):
    """Small overview of queue health using the review SLA policy."""
    tickets = db.scalars(
        select(models.Ticket)
        .where(models.Ticket.owner_id == current_user.id)
        .order_by(models.Ticket.created_at.asc())
    ).all()

    now = datetime.now(UTC)
    status_counts = {status.value: 0 for status in models.TicketStatus}
    evaluated: list[tuple[models.Ticket, schemas.SLAState, datetime]] = []

    for ticket in tickets:
        status_counts[ticket.status.value] += 1
        state, deadline = evaluate(
            ticket.created_at,
            ticket.priority,
            ticket.status,
            ticket.approved_at,
            ticket.updated_at,
            now,
        )
        evaluated.append((ticket, state, deadline))

    open_items = [item for item in evaluated if item[0].status in OPEN_STATUSES]
    queue = sorted(open_items, key=lambda item: item[2])[:5]

    start_of_today = datetime.combine(now.date(), time.min, tzinfo=UTC)
    approved_today = sum(
        1
        for ticket in tickets
        if ticket.approved_at and as_utc(ticket.approved_at) >= start_of_today
    )

    approved = [ticket for ticket in tickets if ticket.approved_at is not None]
    edited = sum(1 for ticket in approved if ticket.draft_edited)
    unedited_percent = (
        round(100 * (len(approved) - edited) / len(approved)) if approved else None
    )

    return schemas.DashboardRead(
        total_tickets=len(tickets),
        status_counts=status_counts,
        awaiting_review=status_counts[models.TicketStatus.AWAITING_REVIEW.value],
        overdue=sum(1 for _, state, _ in open_items if state == schemas.SLAState.BREACHED),
        at_risk=sum(1 for _, state, _ in open_items if state == schemas.SLAState.AT_RISK),
        approved_today=approved_today,
        approval_quality=schemas.ApprovalQuality(
            approved=len(approved),
            edited=edited,
            unedited_percent=unedited_percent,
        ),
        queue=[
            schemas.DashboardTicket(
                id=ticket.id,
                subject=ticket.subject,
                customer_email=ticket.customer_email,
                status=ticket.status,
                priority=ticket.priority,
                due_at=deadline,
                state=state,
                minutes_left=minutes_until(deadline, now),
            )
            for ticket, state, deadline in queue
        ],
    )
