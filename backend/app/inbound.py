import hmac
import logging

from fastapi import (
    APIRouter,
    Depends,
    Header,
    HTTPException,
    Request,
    Response,
    status,
)
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from . import models, schemas
from .config import get_settings
from .db import get_db
from .rate_limit import enforce, inbound_ip_limiter
from .security_log import client_ip, log_event
from .tickets import record_event

router = APIRouter(prefix="/api/v1/inbound", tags=["inbound"])


def get_inbound_secret() -> str:
    """Overridable dependency so tests do not depend on process env."""
    return get_settings().inbound_webhook_secret


def find_existing(db: Session, owner_id: int, external_id: str) -> models.Ticket | None:
    """Provider message ids are unique per inbox, so this is the dedupe lookup."""
    return db.scalar(
        select(models.Ticket).where(
            models.Ticket.owner_id == owner_id,
            models.Ticket.external_id == external_id,
        )
    )


@router.post(
    "",
    response_model=schemas.TicketRead,
    status_code=status.HTTP_201_CREATED,
)
def receive_message(
    payload: schemas.InboundMessage,
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
    x_inbound_secret: str | None = Header(default=None),
    secret: str = Depends(get_inbound_secret),
):
    """Accept a message from a trusted channel.

    The shared secret is the trust boundary: only a configured adapter (an
    email provider, chat widget, helpdesk) may push messages. ``external_id``
    is the provider's message id, so retries return the existing ticket instead
    of creating duplicates.
    """
    # Limit before checking the secret so guessing is expensive.
    enforce(
        inbound_ip_limiter,
        client_ip(request),
        scope="inbound_ip",
        request=request,
    )
    if not secret:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Inbound webhook is not configured",
        )
    if not x_inbound_secret or not hmac.compare_digest(x_inbound_secret, secret):
        log_event(
            "inbound.rejected",
            request,
            level=logging.WARNING,
            reason="invalid_secret",
        )
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid inbound secret",
        )

    owner = db.scalar(
        select(models.User).where(models.User.email == payload.owner_email.lower())
    )
    if owner is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Owner account not found",
        )

    existing = find_existing(db, owner.id, payload.external_id)
    if existing is not None:
        response.status_code = status.HTTP_200_OK
        return existing

    ticket = models.Ticket(
        owner_id=owner.id,
        customer_email=payload.customer_email.lower(),
        subject=payload.subject,
        body=payload.body,
        external_id=payload.external_id,
    )
    db.add(ticket)
    try:
        db.flush()  # Need the id before writing the audit event.
    except IntegrityError:
        # Two retries raced past the lookup; the unique constraint picked a
        # winner. Return that ticket instead of surfacing a 500.
        db.rollback()
        existing = find_existing(db, owner.id, payload.external_id)
        if existing is None:
            raise
        response.status_code = status.HTTP_200_OK
        return existing
    record_event(
        db, ticket, owner, models.AuditAction.CREATED, "Received via inbound webhook"
    )
    db.commit()
    db.refresh(ticket)
    return ticket
