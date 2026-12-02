import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { api } from '../api'
import {
  Empty,
  ErrorBanner,
  PriorityTag,
  SLATag,
  StatusTag,
} from '../components/ui'

function formatDuration(minutes) {
  if (minutes < 60) return `${minutes}m`
  const hours = Math.floor(minutes / 60)
  const rest = minutes % 60
  return rest ? `${hours}h ${rest}m` : `${hours}h`
}

function formatTimeLeft(ticket) {
  const minutes = ticket.minutes_left
  if (minutes == null) return '—'
  return minutes < 0
    ? `${formatDuration(-minutes)} over`
    : `${formatDuration(minutes)} left`
}

export default function Dashboard() {
  const [data, setData] = useState(null)
  const [error, setError] = useState('')
  const [reload, setReload] = useState(0)

  useEffect(() => {
    api
      .dashboard()
      .then((result) => {
        setData(result)
        setError('')
      })
      .catch((err) => setError(err.message))
  }, [reload])

  const metrics = data
    ? [
        ['Awaiting review', data.awaiting_review, 'need a human'],
        ['Overdue', data.overdue, 'past SLA'],
        ['At risk', data.at_risk, 'last 25% of window'],
        ['Approved today', data.approved_today, 'human decisions'],
      ]
    : []

  return (
    <div>
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <p className="ds-eyebrow">Overview</p>
          <h1 className="ds-title mt-1.5 font-serif">Queue health</h1>
          <p className="ds-subtitle">
            {data ? `${data.total_tickets} total tickets · ` : ''}
            Clock starts at creation and stops at approval.
          </p>
        </div>
        <button
          onClick={() => setReload((value) => value + 1)}
          className="ds-btn-secondary"
        >
          Refresh
        </button>
      </div>

      <div className="mt-5">
        <ErrorBanner message={error} />
      </div>

      {!data ? (
        <p className="text-[12px] text-muted">{error ? '' : 'Loading…'}</p>
      ) : (
        <>
          <div className="ds-metric-grid">
            {metrics.map(([label, value, note]) => (
              <div key={label} className="ds-metric">
                <p className="ds-section-title">{label}</p>
                <p className="ds-metric-value">{value}</p>
                <p className="mt-2 text-[11px] text-faint">{note}</p>
              </div>
            ))}
          </div>

          <div className="ds-card ds-card-pad mt-4 flex flex-wrap items-center justify-between gap-3">
            <div>
              <p className="ds-section-title">Draft acceptance</p>
              <p className="mt-2 text-[11px] text-muted">
                {data.approval_quality.approved === 0
                  ? 'No approvals yet.'
                  : `${data.approval_quality.unedited_percent}% of approved drafts shipped without edits · ${data.approval_quality.edited} edited of ${data.approval_quality.approved} approved.`}
              </p>
            </div>
            <p className="ds-metric-value">
              {data.approval_quality.unedited_percent == null
                ? '—'
                : `${data.approval_quality.unedited_percent}%`}
            </p>
          </div>

          <div className="ds-card ds-card-pad mt-4 flex flex-wrap items-center justify-between gap-3">
            <p className="ds-section-title">Review SLA</p>
            <p className="text-[11px] text-muted">
              Urgent 1h · High 4h · Medium 24h · Low 72h · Untriaged 24h. No
              auto-send — approval is the finish line.
            </p>
          </div>

          <section className="ds-card mt-4 overflow-hidden">
            <div className="flex items-center justify-between gap-3 border-b border-hairline px-4 py-3">
              <p className="ds-section-title">Next up</p>
              <span className="text-[10px] text-faint">
                Nearest deadline first · top 5
              </span>
            </div>
            <table className="ds-table">
              <thead>
                <tr>
                  <th>Ticket</th>
                  <th>Customer</th>
                  <th>Priority</th>
                  <th>Status</th>
                  <th>SLA</th>
                  <th className="w-[64px] text-right">Open</th>
                </tr>
              </thead>
              <tbody>
                {data.queue.map((ticket) => (
                  <tr key={ticket.id}>
                    <td className="font-medium text-ink">{ticket.subject}</td>
                    <td className="text-muted">{ticket.customer_email}</td>
                    <td>
                      <PriorityTag priority={ticket.priority} />
                    </td>
                    <td>
                      <StatusTag status={ticket.status} />
                    </td>
                    <td>
                      <div className="flex items-center gap-2">
                        <SLATag state={ticket.state} />
                        <span className="text-[11px] text-muted">
                          {formatTimeLeft(ticket)}
                        </span>
                      </div>
                    </td>
                    <td className="text-right">
                      <Link
                        to={`/tickets/${ticket.id}`}
                        className="text-[12px] font-medium text-ink underline decoration-hairline underline-offset-4 hover:decoration-ink"
                      >
                        Open
                      </Link>
                    </td>
                  </tr>
                ))}
                {data.queue.length === 0 && (
                  <tr>
                    <td colSpan="6">
                      <Empty>No open tickets. The queue is clear.</Empty>
                    </td>
                  </tr>
                )}
              </tbody>
            </table>
          </section>
        </>
      )}
    </div>
  )
}
