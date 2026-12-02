from .models import Priority, TicketStatus

# Plain-code guardrails: no LLM gets to decide these on its own.
URGENT_MARKERS = ("fraud", "lawsuit", "legal action", "breach", "urgent", "immediately")

# A tiny finite-state machine. Endpoints ask these functions instead of
# trusting a client to send a "valid" status.
ALLOWED_TRANSITIONS: dict[TicketStatus, set[TicketStatus]] = {
    TicketStatus.NEW: {TicketStatus.AWAITING_REVIEW, TicketStatus.RESOLVED},
    TicketStatus.TRIAGED: {TicketStatus.AWAITING_REVIEW, TicketStatus.RESOLVED},
    TicketStatus.AWAITING_REVIEW: {
        TicketStatus.APPROVED,
        TicketStatus.REJECTED,
        TicketStatus.RESOLVED,
    },
    TicketStatus.APPROVED: {TicketStatus.SENT, TicketStatus.RESOLVED},
    TicketStatus.REJECTED: {TicketStatus.AWAITING_REVIEW, TicketStatus.RESOLVED},
    TicketStatus.SENT: {TicketStatus.RESOLVED},
    TicketStatus.RESOLVED: set(),
}

TRIAGE_ALLOWED_FROM = {
    TicketStatus.NEW,
    TicketStatus.TRIAGED,
    TicketStatus.AWAITING_REVIEW,
    TicketStatus.REJECTED,
}


def escalate_priority(model_priority: Priority, message: str) -> Priority:
    """Deterministic override: explicit crisis language always wins."""
    lowered = message.lower()
    if any(marker in lowered for marker in URGENT_MARKERS):
        return Priority.URGENT
    return model_priority


def decide_status() -> TicketStatus:
    """Every AI draft waits for a human. This is the product's core rule."""
    return TicketStatus.AWAITING_REVIEW


def valid_citation_ids(source_ids: list[int], retrieved_ids: set[int]) -> bool:
    """Reject invented citations before they reach a customer."""
    if retrieved_ids and not source_ids:
        return False
    return set(source_ids).issubset(retrieved_ids)


def can_transition(current: TicketStatus, target: TicketStatus) -> bool:
    """Only permit the next step in the workflow, never a shortcut."""
    return current == target or target in ALLOWED_TRANSITIONS.get(current, set())


def can_triage(current: TicketStatus) -> bool:
    """Approved/sent/resolved tickets are frozen; rejected ones can retry."""
    return current in TRIAGE_ALLOWED_FROM


def can_approve(current: TicketStatus, draft_reply: str | None) -> bool:
    """A human may approve only an existing draft awaiting review."""
    has_draft = bool(draft_reply and draft_reply.strip())
    return current == TicketStatus.AWAITING_REVIEW and has_draft


def can_edit_draft(current: TicketStatus, draft_reply: str | None) -> bool:
    """Editing is the human half of the loop, so it stops at approval."""
    has_draft = bool(draft_reply and draft_reply.strip())
    return current == TicketStatus.AWAITING_REVIEW and has_draft


def can_reject(current: TicketStatus) -> bool:
    """Reject sends a draft back for revision, not into the customer's inbox."""
    return current == TicketStatus.AWAITING_REVIEW
