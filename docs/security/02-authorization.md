# 02 — Authorization and access control

> **Status:** Implemented for tickets and knowledge. A full permission system is **Planned**.
> **Code:** `backend/app/tickets.py`, `knowledge.py`, `deps.py`, `routing.py`, `models.py`
> **Tests:** `backend/tests/test_tickets.py`, `test_knowledge.py`, `test_hardening.py`

## The 60-second version

Authentication says *who* you are. Authorization says *what* you may do. DraftDesk enforces
authorization on the server, not by hiding buttons:

- A ticket query always includes `owner_id`, so another user's ticket returns `404`.
- Approved knowledge is shared with every signed-in user; pending/rejected knowledge is visible
  only to its owner and admins.
- Only admins approve, reject, or delete knowledge.
- Ticket status changes go through a small state machine, so a client cannot skip steps.

## Words you need

| Term | Plain English |
| --- | --- |
| IDOR | Insecure Direct Object Reference. Changing an ID to reach someone else's object. |
| BOLA | Broken Object Level Authorization. The API-level name for the same bug. |
| Ownership check | Comparing the object's `owner_id` with the current user's id. |
| Role check | Comparing a user attribute (`is_admin`) with what the action requires. |
| Deny by default | If a rule does not explicitly allow it, refuse it. |
| 404 vs 403 | 404 hides existence; 403 says “you may not.” DraftDesk uses 404 for other users' objects. |
| State machine | A list of allowed status transitions. |

## How DraftDesk enforces it

### Tickets: ownership is part of the query

`tickets.get_owned_ticket` does not fetch a ticket and then compare owners. It adds
`Ticket.owner_id == current_user.id` to the `WHERE` clause. If the row is not found, it raises
`404`. This is stronger and simpler than a post-fetch check: another user's ticket is
indistinguishable from a ticket that does not exist.

Every ticket route uses it: read, list, update status, edit draft, approve, reject, delete,
audit events, and triage. `list_tickets` also starts its filters with the owner id.

### Knowledge: shared approved, private pending

`knowledge.get_visible_document` allows:

- any approved document (shared team source of truth);
- any document owned by the caller (so a member can see their own pending/rejected submission);
- anything, if the caller is an admin.

If none apply, it returns `404` rather than `403`, so document statuses do not leak.

`list_documents` mirrors the same rule: non-admins see `status == approved OR owner_id == me`.
Admins see everything and can filter by status.

Editing follows a different rule:

- The owner or an admin may edit.
- A member edit to an approved document sets it back to `pending`, so unreviewed text cannot
  immediately influence triage.
- An admin edit stays approved.
- The new embedding is computed before the row is changed. If Gemini fails, the document is not
  half-edited.

Deletion is admin-only. Non-admins get `403` and a `knowledge.delete_denied` security event.

### Admin checks

`deps.get_current_admin` calls `get_current_user` first, then requires `current_user.is_admin`.
It protects:

- knowledge approve/reject/delete;
- `GET /api/v1/tickets/performance` (all accounts).

`GET /api/v1/tickets/performance/{user_id}` is self-or-admin: a member can see their own metrics,
an admin can see anyone's.

### Workflow rules are server-side

`routing.py` is plain Python, not an LLM decision:

- `decide_status()` always returns `awaiting_review` for a new AI draft.
- `can_transition()` only allows the next step in `ALLOWED_TRANSITIONS`.
- `can_approve()`, `can_edit_draft()`, and `can_reject()` require an existing draft in
  `awaiting_review`.
- `valid_citation_ids()` rejects source ids the retrieval step did not return.

A client cannot send `status: sent` and skip human review.

## Where the code is

| File / function | Responsibility |
| --- | --- |
| `tickets.get_owned_ticket` | Owner-scoped lookup; 404 for other users |
| `tickets.list_tickets` | Owner filter on the list query |
| `knowledge.get_visible_document` | Shared-approved / own-pending / admin visibility |
| `knowledge.list_documents` | Same visibility rule in SQL |
| `knowledge.update_document` | Owner/admin edit; member edit reopens review |
| `knowledge.delete_document` | Admin-only delete |
| `deps.get_current_admin` | Admin dependency |
| `routing.py` | Ticket state machine and AI guardrails |
| `models.py` | `owner_id` foreign keys with `ON DELETE CASCADE` |

## How this came to be

- Tickets were owner-scoped from the first schema because the product is a personal inbox.
- The first knowledge base was also owner-scoped. That was safe but made the “team source of
  truth” idea impossible: every user had a private collection.
- Migration `0011` added `status` and `source_type`. Existing rows were migrated to `approved`
  so the shared behavior started from a sensible baseline.
- Member submissions became `pending`; admins got approve/reject/delete. Member edits reopen
  review because otherwise a member could get text approved once and silently change it later.
- The security pass added explicit tests and security logs for denied moderation.

## Known gaps

| Gap | Consequence | Upgrade path |
| --- | --- | --- |
| Binary `is_admin` only | No fine-grained permissions | Roles + permissions (`knowledge:approve`, `ticket:manage_all`, `admin:users`) |
| Admin appointment is manual SQL | No UI, no audit row for the appointment | Audited admin-management flow |
| Admins can read all knowledge | Intended, but broad | Document/tenant scoping if the product becomes multi-tenant |
| No tenant boundary | One deployment = one team | Add `organization_id` to every object if needed |
| Audit events exist for tickets, not knowledge | Knowledge moderation only goes to logs | Add DB-backed knowledge audit if required |

## Hands-on checks

Run the IDOR/role tests:

```powershell
cd D:\DraftDesk\backend
.\.venv\Scripts\python.exe -m pytest -q tests/test_tickets.py tests/test_knowledge.py tests/test_hardening.py
```

Manual check:

1. Register two users, A and B.
2. As A, create a ticket. Note its id.
3. As B, request `/api/v1/tickets/<id>`. Expect `404`, not `200` or `403`.
4. As A, create a knowledge document (it is `pending`). As B, list knowledge and confirm it is
   absent.

## Senior-review questions

- “Can user A reach user B's object by changing an id in the URL or body?”
- “Are authorization checks in the query or after the fetch?”
- “Does the API leak whether someone else's object exists?”
- “Can a member get content approved, then change it without review?”
- “Which actions are admin-only, and are they all tested?”

## Next step

Move from a boolean to explicit permissions only when there is a real admin UI and audit trail.
Until then, a bigger role system would be decorative.
