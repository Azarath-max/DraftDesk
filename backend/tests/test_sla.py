from datetime import UTC, datetime, timedelta

from app.models import Priority, TicketStatus
from app.schemas import SLAState
from app.sla import due_at, evaluate, minutes_until, sla_hours

NOW = datetime(2026, 12, 1, 12, tzinfo=UTC)


def test_sla_targets_are_priority_based():
    assert sla_hours(Priority.URGENT) == 1
    assert sla_hours(Priority.HIGH) == 4
    assert sla_hours(Priority.MEDIUM) == 24
    assert sla_hours(Priority.LOW) == 72


def test_untriaged_ticket_uses_medium_target():
    assert sla_hours(None) == 24
    assert due_at(NOW, None) == NOW + timedelta(hours=24)


def test_open_ticket_states():
    created = NOW - timedelta(hours=2, minutes=30)
    state, deadline = evaluate(
        created, Priority.HIGH, TicketStatus.AWAITING_REVIEW, None, created, NOW
    )
    assert state == SLAState.ON_TRACK
    assert deadline == NOW + timedelta(hours=1, minutes=30)

    created = NOW - timedelta(hours=3, minutes=15)
    state, _ = evaluate(
        created, Priority.HIGH, TicketStatus.AWAITING_REVIEW, None, created, NOW
    )
    assert state == SLAState.AT_RISK

    created = NOW - timedelta(hours=5)
    state, _ = evaluate(
        created, Priority.HIGH, TicketStatus.AWAITING_REVIEW, None, created, NOW
    )
    assert state == SLAState.BREACHED


def test_approved_ticket_clock_stops_at_approval():
    created = NOW - timedelta(hours=2)
    state, _ = evaluate(
        created,
        Priority.MEDIUM,
        TicketStatus.APPROVED,
        NOW - timedelta(hours=1),
        NOW,
        NOW,
    )
    assert state == SLAState.MET

    state, _ = evaluate(
        created,
        Priority.MEDIUM,
        TicketStatus.APPROVED,
        NOW - timedelta(hours=1),
        NOW,
        NOW + timedelta(days=2),
    )
    assert state == SLAState.MET


def test_late_approval_is_breached_even_though_done():
    created = NOW - timedelta(hours=48)
    state, _ = evaluate(
        created,
        Priority.MEDIUM,
        TicketStatus.APPROVED,
        NOW - timedelta(hours=1),
        NOW,
        NOW,
    )
    assert state == SLAState.BREACHED


def test_minutes_until_can_be_negative():
    deadline = NOW + timedelta(minutes=30)
    assert minutes_until(deadline, NOW) == 30
    assert minutes_until(deadline, NOW + timedelta(hours=1)) == -30


def test_deadline_is_breached_at_exact_due_time():
    created = NOW - timedelta(hours=4)  # High SLA = 4h.
    state, _ = evaluate(
        created, Priority.HIGH, TicketStatus.AWAITING_REVIEW, None, created, NOW
    )
    assert state == SLAState.BREACHED


def test_at_risk_starts_at_exact_threshold():
    created = NOW - timedelta(hours=3)  # 1h left = last 25% of a 4h window.
    state, _ = evaluate(
        created, Priority.HIGH, TicketStatus.AWAITING_REVIEW, None, created, NOW
    )
    assert state == SLAState.AT_RISK


def test_approval_at_exact_deadline_is_met():
    created = NOW - timedelta(hours=24)  # Medium SLA = 24h.
    state, _ = evaluate(
        created, Priority.MEDIUM, TicketStatus.APPROVED, NOW, NOW, NOW
    )
    assert state == SLAState.MET


def test_naive_timestamps_are_treated_as_utc():
    created = datetime(2026, 12, 1, 10)  # Naive; high SLA gives a 14:00Z deadline.
    state, deadline = evaluate(
        created, Priority.HIGH, TicketStatus.NEW, None, created, NOW
    )
    assert deadline == datetime(2026, 12, 1, 14, tzinfo=UTC)
    assert state == SLAState.ON_TRACK

