from datetime import UTC, datetime, timedelta

from .models import Priority, TicketStatus
from .schemas import SLAState

# Review SLA, not delivery SLA: the clock stops when a human approves.
SLA_HOURS: dict[Priority, int] = {
    Priority.URGENT: 1,
    Priority.HIGH: 4,
    Priority.MEDIUM: 24,
    Priority.LOW: 72,
}
DEFAULT_PRIORITY = Priority.MEDIUM
AT_RISK_FRACTION = 0.25  # Last quarter of the window.

OPEN_STATUSES = {
    TicketStatus.NEW,
    TicketStatus.TRIAGED,
    TicketStatus.AWAITING_REVIEW,
    TicketStatus.REJECTED,
}
DONE_STATUSES = {
    TicketStatus.APPROVED,
    TicketStatus.SENT,
    TicketStatus.RESOLVED,
}


def as_utc(value: datetime) -> datetime:
    """Normalize DB timestamps so comparisons never mix naive and aware."""
    if value.tzinfo is None:
        return value.replace(tzinfo=UTC)
    return value.astimezone(UTC)


def sla_hours(priority: Priority | None) -> int:
    """Untriaged tickets use the medium target until a priority exists."""
    return SLA_HOURS.get(priority or DEFAULT_PRIORITY, SLA_HOURS[DEFAULT_PRIORITY])


def due_at(created_at: datetime, priority: Priority | None) -> datetime:
    return as_utc(created_at) + timedelta(hours=sla_hours(priority))


def evaluate(
    created_at: datetime,
    priority: Priority | None,
    status: TicketStatus,
    approved_at: datetime | None,
    updated_at: datetime,
    now: datetime | None = None,
) -> tuple[SLAState, datetime]:
    """Return the SLA state and deadline for one ticket."""
    deadline = due_at(created_at, priority)
    current = as_utc(now or datetime.now(UTC))

    if status in DONE_STATUSES:
        finished = as_utc(approved_at or updated_at)
        state = SLAState.MET if finished <= deadline else SLAState.BREACHED
        return state, deadline

    remaining = deadline - current
    if remaining <= timedelta(0):
        return SLAState.BREACHED, deadline
    if remaining <= timedelta(hours=sla_hours(priority) * AT_RISK_FRACTION):
        return SLAState.AT_RISK, deadline
    return SLAState.ON_TRACK, deadline


def minutes_until(deadline: datetime, now: datetime | None = None) -> int:
    """Positive = time left; negative = minutes overdue."""
    current = as_utc(now or datetime.now(UTC))
    return int((as_utc(deadline) - current).total_seconds() // 60)
