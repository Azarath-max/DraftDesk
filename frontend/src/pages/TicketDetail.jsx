import { useEffect, useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import { api } from '../api'
import {
  Empty,
  ErrorBanner,
  KeyValue,
  PriorityTag,
  StatusTag,
} from '../components/ui'

const actionLabels = {
  created: 'Opened',
  triaged: 'Drafted',
  draft_edited: 'Draft edited',
  approved: 'Approved',
  rejected: 'Rejected',
  status_changed: 'Status changed',
}

const actionColors = {
  created: "#2196F5",        // vibrant blue
  triaged: "#4CAF50",        // vibrant green
  draft_edited: "#FF9800",   // vibrant orange
  approved: "#00BCD4",       // vibrant cyan
  rejected: "#F44336",       // vibrant red
  status_changed: "#9C27B0", // vibrant purple
}

function draftTagLabel(status) {
  if (status === 'approved') return 'Approved · unsent'
  if (status === 'rejected') return 'Rejected'
  return 'Unsent'
}

function formatTime(value) {
  return new Date(value).toLocaleString(undefined, {
    month: 'short',
    day: 'numeric',
    hour: '2-digit',
    minute: '2-digit',
  })
}

export default function TicketDetail() {
  const { id } = useParams()
  const [ticket, setTicket] = useState(null)
  const [documents, setDocuments] = useState([])
  const [events, setEvents] = useState([])
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const [showReject, setShowReject] = useState(false)
  const [reason, setReason] = useState('')
  const [editingDraft, setEditingDraft] = useState(false)
  const [draftText, setDraftText] = useState('')

  async function load() {
    try {
      const [foundTicket, docs, history] = await Promise.all([
        api.ticket(id),
        api.knowledge({ limit: 100 }),
        api.events(id),
      ])
      setTicket(foundTicket)
      setDocuments(docs.items)
      setEvents(history)
      setError('')
    } catch (err) {
      setError(err.message)
    }
  }

  useEffect(() => {
    setEditingDraft(false)
    load()
  }, [id])

  async function runAction(action) {
    setBusy(true)
    setError('')
    try {
      await action()
      setShowReject(false)
      setReason('')
      await load()
      return true
    } catch (err) {
      setError(err.message)
      return false
    } finally {
      setBusy(false)
    }
  }

  async function saveDraft() {
    const saved = await runAction(() => api.editDraft(id, draftText.trim()))
    if (saved) setEditingDraft(false)
  }

  if (!ticket) {
    return <p className="text-[12px] text-muted">{error || 'Loading…'}</p>
  }

  const titles = new Map(documents.map((doc) => [doc.id, doc.title]))
  const inReview = ticket.status === 'awaiting_review' && Boolean(ticket.draft_reply)
  const canDraft = ['new', 'triaged', 'rejected', 'awaiting_review'].includes(
    ticket.status,
  )

  return (
    <div>
      <Link to="/tickets" className="ds-link">
        ← Back to inbox
      </Link>

      <div className="mt-3 flex flex-wrap items-start justify-between gap-4">
        <div className="min-w-0">
          <p className="ds-eyebrow">Ticket #{ticket.id}</p>
          <h1 className="ds-title mt-1 font-serif">{ticket.subject}</h1>
          <p className="ds-subtitle">from {ticket.customer_email}</p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <StatusTag status={ticket.status} />
          {canDraft && !inReview && (
            <button
              onClick={() => runAction(() => api.triage(id))}
              disabled={busy}
              className="ds-btn-primary"
            >
              {busy ? 'Working…' : ticket.draft_reply ? 'Regenerate' : 'Run triage'}
            </button>
          )}
          {inReview && (
            <>
              <button
                onClick={() => runAction(() => api.triage(id))}
                disabled={busy}
                className="ds-btn-secondary"
              >
                Regenerate
              </button>
              <button
                onClick={() => setShowReject((value) => !value)}
                disabled={busy}
                className="ds-btn-danger"
              >
                Reject
              </button>
              <button
                onClick={() => runAction(() => api.approve(id))}
                disabled={busy}
                className="ds-btn-primary"
              >
                Approve
              </button>
            </>
          )}
        </div>
      </div>

      <div className="mt-4">
        <ErrorBanner message={error} />
      </div>

      {showReject && inReview && (
        <div className="ds-card ds-card-pad mt-4">
          <p className="ds-section-title">Rejection note</p>
          <textarea
            value={reason}
            onChange={(event) => setReason(event.target.value)}
            placeholder="What should change? (optional)"
            rows={2}
            className="ds-textarea mt-2"
          />
          <div className="mt-3 flex items-center gap-2">
            <button
              onClick={() => runAction(() => api.reject(id, reason))}
              disabled={busy}
              className="ds-btn-danger"
            >
              Confirm reject
            </button>
            <button
              onClick={() => {
                setShowReject(false)
                setReason('')
              }}
              className="ds-btn-quiet"
            >
              Cancel
            </button>
          </div>
        </div>
      )}

      <div className="mt-4 grid gap-4 lg:grid-cols-[minmax(0,1fr)_300px]">
        <div className="space-y-4">
          <section className="ds-card ds-card-pad">
            <p className="ds-section-title">Customer message</p>
            <p className="mt-3 whitespace-pre-wrap text-[13px] leading-6 text-ink">
              {ticket.body}
            </p>
          </section>

          <section className="ds-card ds-card-pad">
            <div className="flex items-center justify-between gap-3">
              <p className="ds-section-title">Draft reply</p>
              <div className="flex items-center gap-2">
                {ticket.draft_edited && (
                  <span className="ds-tag ds-tag-triaged">Edited</span>
                )}
                {ticket.draft_reply && (
                  <span className="ds-tag ds-tag-awaiting">
                    {draftTagLabel(ticket.status)}
                  </span>
                )}
                {inReview && !editingDraft && (
                  <button
                    onClick={() => {
                      setDraftText(ticket.draft_reply)
                      setEditingDraft(true)
                    }}
                    disabled={busy}
                    className="ds-btn-quiet"
                  >
                    Edit
                  </button>
                )}
              </div>
            </div>
            {ticket.draft_reply ? (
              <>
                {editingDraft ? (
                  <div className="mt-3">
                    <textarea
                      value={draftText}
                      onChange={(event) => setDraftText(event.target.value)}
                      rows={8}
                      maxLength={8000}
                      className="ds-textarea"
                    />
                    <div className="mt-2 flex items-center gap-2">
                      <button
                        onClick={saveDraft}
                        disabled={
                          busy ||
                          !draftText.trim() ||
                          draftText.trim() === ticket.draft_reply
                        }
                        className="ds-btn-primary"
                      >
                        {busy ? 'Saving…' : 'Save draft'}
                      </button>
                      <button
                        onClick={() => setEditingDraft(false)}
                        disabled={busy}
                        className="ds-btn-quiet"
                      >
                        Cancel
                      </button>
                    </div>
                    <p className="mt-2 text-[10px] text-faint">
                      Saving records “Draft edited” in the audit trail. Nothing is
                      sent.
                    </p>
                  </div>
                ) : (
                  <p className="mt-3 whitespace-pre-wrap text-[13px] leading-6 text-ink">
                    {ticket.draft_reply}
                  </p>
                )}
                <div className="ds-note mt-4">
                  <p className="mb-1.5 text-[10px] font-semibold uppercase tracking-[0.12em] text-muted">
                    Cited sources
                  </p>
                  <ul className="space-y-1">
                    {(ticket.source_ids || []).map((sourceId) => (
                      <li key={sourceId} className="text-[11px] text-muted">
                        <span className="font-medium text-ink">#{sourceId}</span>{' '}
                        — {titles.get(sourceId) || 'Unknown document'}
                      </li>
                    ))}
                    {!ticket.source_ids?.length && (
                      <li className="text-[11px] text-faint">None</li>
                    )}
                  </ul>
                  <p className="mt-3">
                    {ticket.status === 'approved'
                      ? 'Approved by an agent. No email provider is connected in this demo.'
                      : 'Nothing is sent automatically. An agent must approve this draft.'}
                  </p>
                </div>
              </>
            ) : (
              <div className="mt-3">
                <Empty>No draft yet. Run triage to generate one from the knowledge base.</Empty>
              </div>
            )}
          </section>
        </div>

        <aside className="space-y-4">
          <section className="ds-card ds-card-pad">
            <p className="ds-section-title">Triage</p>
            <dl className="mt-2">
              <KeyValue label="Status">
                <StatusTag status={ticket.status} />
              </KeyValue>
              <KeyValue label="Priority">
                <PriorityTag priority={ticket.priority} />
              </KeyValue>
              <KeyValue label="Category">{ticket.category || '—'}</KeyValue>
              <KeyValue label="Sentiment">{ticket.sentiment || '—'}</KeyValue>
            </dl>
          </section>

          <section className="ds-card ds-card-pad">
            <p className="ds-section-title">Activity</p>
            <ol className="mt-3 space-y-3">
              {events.map((event) => (
                <li key={event.id} className="flex gap-2.5">
                  <span className="mt-[6px] h-[6px] w-[6px] shrink-0 rounded-full" style={{ backgroundColor: actionColors[event.action] || '#c9c5bc' }} />
                  <div className="min-w-0 flex-1">
                    <div className="flex items-baseline justify-between gap-3">
                      <span className="text-[12px] font-medium text-ink">
                        {actionLabels[event.action] || event.action}
                      </span>
                      <span className="shrink-0 text-[10px] text-faint">
                        {formatTime(event.created_at)}
                      </span>
                    </div>
                    {event.detail && (
                      <p className="mt-0.5 text-[11px] leading-4 text-muted">
                        {event.detail}
                      </p>
                    )}
                    <p className="text-[10px] text-faint">{event.actor_email}</p>
                  </div>
                </li>
              ))}
              {events.length === 0 && (
                <li className="text-[11px] text-faint">No activity recorded.</li>
              )}
            </ol>
          </section>
        </aside>
      </div>
    </div>
  )
}
