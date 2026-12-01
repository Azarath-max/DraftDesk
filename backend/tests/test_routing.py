from app.models import Priority, TicketStatus
from app.routing import (
    can_approve,
    can_reject,
    can_transition,
    can_triage,
    decide_status,
    escalate_priority,
    valid_citation_ids,
)


def test_status_is_always_human_review():
    assert decide_status() == TicketStatus.AWAITING_REVIEW


def test_urgent_language_overrides_model_priority():
    assert escalate_priority(Priority.LOW, "This is fraud!") == Priority.URGENT
    assert escalate_priority(Priority.MEDIUM, "Legal action pending") == Priority.URGENT


def test_normal_message_keeps_model_priority():
    assert escalate_priority(Priority.HIGH, "Please help with my invoice") == Priority.HIGH


def test_citations_must_exist_in_retrieved_documents():
    assert valid_citation_ids([1, 2], {1, 2, 3}) is True
    assert valid_citation_ids([9], {1, 2}) is False


def test_citation_required_when_documents_exist():
    assert valid_citation_ids([], {1, 2}) is False
    assert valid_citation_ids([], set()) is True


def test_status_transitions_follow_the_workflow():
    assert can_transition(TicketStatus.NEW, TicketStatus.AWAITING_REVIEW) is True
    assert can_transition(TicketStatus.AWAITING_REVIEW, TicketStatus.APPROVED) is True
    assert can_transition(TicketStatus.AWAITING_REVIEW, TicketStatus.REJECTED) is True
    assert can_transition(TicketStatus.NEW, TicketStatus.SENT) is False
    assert can_transition(TicketStatus.APPROVED, TicketStatus.NEW) is False
    assert can_transition(TicketStatus.RESOLVED, TicketStatus.APPROVED) is False


def test_approval_requires_a_draft_awaiting_review():
    assert can_approve(TicketStatus.AWAITING_REVIEW, "A real draft") is True
    assert can_approve(TicketStatus.AWAITING_REVIEW, "   ") is False
    assert can_approve(TicketStatus.NEW, "A real draft") is False


def test_rejection_only_applies_to_review():
    assert can_reject(TicketStatus.AWAITING_REVIEW) is True
    assert can_reject(TicketStatus.APPROVED) is False


def test_triage_can_retry_but_cannot_reopen_approved_work():
    assert can_triage(TicketStatus.REJECTED) is True
    assert can_triage(TicketStatus.AWAITING_REVIEW) is True
    assert can_triage(TicketStatus.APPROVED) is False
    assert can_triage(TicketStatus.SENT) is False

