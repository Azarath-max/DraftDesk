# Demo — AI drafts, human decides

A walkthrough of the live app. Every screenshot is a real capture — no mockups and no invented UI.

- **App:** <https://draft-desk-topaz.vercel.app>
- **API:** <https://draftdesk.onrender.com>
- **Your own inbox:** register at [`/register`](https://draft-desk-topaz.vercel.app/register) — each account gets a private inbox.

## Watch the 30-second demos

- **Member flow (30s):** [`demo/draftdesk-demo-30s.mp4`](demo/draftdesk-demo-30s.mp4)
- **Admin flow (30s):** [`demo/draftdesk-admin-30s.mp4`](demo/draftdesk-admin-30s.mp4)

Both are 1920×1080 H.264 at 30 fps, built from the real screenshots in this folder. The member
screens are production captures from **Dec 2, 2026**. The admin screens are local captures from
**Dec 6, 2026** against a seeded demo workspace (two accounts, five knowledge documents, six
tickets) — the UI is real, the data is demo data.

To use these on LinkedIn or Facebook, upload the MP4 directly; the captions are burned in, so
they autoplay silently.

## The story

A customer email arrives through the inbound webhook. Gemini triages it against the knowledge
base and drafts a reply with citations. The ticket stops at `awaiting_review`, because a human
must approve or reject. The decision lands in the audit trail, and approval alone never sends
anything.

## 1. The inbox

![Inbox with tickets](demo/01-inbox.png)

Messages do not come from a form in the app. They arrive through `POST /api/v1/inbound`, which a
channel adapter (email provider, chat widget, helpdesk) calls with a shared secret. The inbox only
reads.

## 2. Simulating a channel adapter

![Simulator filled in](demo/02-simulate.png)

`/simulate` stands in for the email provider. It posts the same payload a real adapter would:
`owner_email` (which workspace), `external_id` (the provider's message id), `customer_email`,
`subject`, and `body`. The secret is checked with a constant-time comparison before anything is
written.

## 3. The message lands as `new`

![Delivered](demo/03-delivered.png)

![New ticket, no draft yet](demo/04-new-ticket.png)

`external_id` is unique per inbox, so a provider retry returns the existing ticket with **200**
instead of creating a duplicate — and a race between two retries is settled by the unique index,
not a 500.

## 4. Triage drafts against the knowledge base

![Awaiting review with draft and citations](demo/05-awaiting-review.png)

Gemini returns priority, category, and sentiment, plus a draft that may cite only the knowledge
documents retrieved for this message (`#1 — Refund policy`). Invented citations are rejected in
`routing.py`; the plain-code rules escalate priority on words like "fraud" or "lawsuit" without
asking the model.

## 5. A human decides

![Editing the AI draft before approval](demo/06-edit-draft.png)

Before approving, an agent can **Edit** the draft in place. Saving appends a `draft_edited` audit
row and marks the ticket `Edited`; this is how you measure the number that matters — the share of
drafts that ship unedited. The audit detail intentionally omits the draft text, because it can
contain customer PII. Regenerating the draft clears the edited flag.

![Approved with audit trail](demo/07-approved.png)

**Approve** moves the ticket to `approved`, stamps `approved_at`, and appends "Draft approved by
agent" to the activity feed. **Reject** requires a reason and sends the ticket back for another
draft. Nothing is sent automatically: no email provider is connected.

The dashboard's **Draft acceptance** card reports that share (`unedited_percent`) so you can tell
whether Gemini is actually saving time or just producing text a human rewrites anyway.

## 6. The dashboard

![Dashboard](demo/08-dashboard.png)

SLA targets are policy, not model output: urgent 1h, high 4h, medium 24h, low 72h. At risk means
the last 25% of the window, so the queue shows what needs a human next.

## 7. Admin surfaces

Admins get a few deliberately separate powers: approve or reject knowledge submissions, delete
documents, and see the team view. Normal agents can add knowledge too, but their submissions stay
`pending` until an admin approves them — so triage can never cite an unreviewed document.

![Admin dashboard](demo/admin/01-dashboard.png)

The dashboard is the same SLA view for everyone; the admin version just sees the whole workspace.

![Knowledge approvals](demo/admin/02-knowledge-approvals.png)

Pending submissions show who submitted them and wait for an explicit **Approve** or **Reject**.
Deletion is also admin-only.

![Team performance](demo/admin/03-team-performance.png)

Team performance comes from ticket ownership plus audit events, not self-reported activity.

![Approved ticket](demo/admin/04-ticket-approved.png)

An approved draft keeps its citations and its `Edited` marker, so the record shows whether a human
changed the model's text.

![Audit trail](demo/admin/05-audit-trail.png)

Every decision — created, triaged, edited, approved, rejected — is on the ticket's activity feed
with the actor and timestamp.

## Reproduce it

```sh
curl -X POST https://draftdesk.onrender.com/api/v1/inbound \
  -H "Content-Type: application/json" \
  -H "X-Inbound-Secret: $INBOUND_WEBHOOK_SECRET" \
  -d '{
        "owner_email": "you@example.com",
        "external_id": "msg-001",
        "customer_email": "customer@example.com",
        "subject": "Where is my order?",
        "body": "My order has not arrived yet."
      }'
```

Then open the ticket, **Run triage**, and **Approve** or **Reject** from the detail page.

## Deliberately out of scope

- **No delivery.** `approved` is the end of the line; wiring SendGrid or SMTP comes next, with the
  same audit trail.
- **Triage is manual.** Production would enqueue it on ingest with a worker instead of a button.
- **Single-owner inboxes.** A shared desk needs workspaces, assignment, and roles — a schema change,
  not a UI toggle.
