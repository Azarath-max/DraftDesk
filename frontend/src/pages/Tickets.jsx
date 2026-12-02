import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { api } from '../api'
import { Empty, ErrorBanner, PriorityTag, StatusTag } from '../components/ui'

const statuses = [
  ['', 'All statuses'],
  ['new', 'New'],
  ['awaiting_review', 'Awaiting review'],
  ['approved', 'Approved'],
  ['rejected', 'Rejected'],
  ['sent', 'Sent'],
  ['resolved', 'Resolved'],
]

export default function Tickets() {
  const [tickets, setTickets] = useState([])
  const [total, setTotal] = useState(0)
  const [status, setStatus] = useState('')
  const [error, setError] = useState('')
  const [reload, setReload] = useState(0)

  useEffect(() => {
    const params = { limit: 50 }
    if (status) params.status = status
    api
      .tickets(params)
      .then((data) => {
        setTickets(data.items)
        setTotal(data.total)
        setError('')
      })
      .catch((err) => setError(err.message))
  }, [status, reload])

  return (
    <div>
      <div className="flex items-end justify-between gap-4">
        <div>
          <p className="ds-eyebrow">Inbox</p>
          <h1 className="ds-title mt-1.5 font-serif">Support queue</h1>
          <p className="ds-subtitle">
            {total} ticket{total === 1 ? '' : 's'} in this view
          </p>
        </div>
        <div className="flex items-center gap-2">
          <select
            aria-label="Filter by status"
            value={status}
            onChange={(event) => setStatus(event.target.value)}
            className="ds-select"
          >
            {statuses.map(([value, label]) => (
              <option key={value || 'all'} value={value}>
                {label}
              </option>
            ))}
          </select>
          <Link to="/simulate" className="ds-btn-secondary">
            Simulate inbound
          </Link>
          <button
            onClick={() => setReload((value) => value + 1)}
            className="ds-btn-secondary"
          >
            Refresh
          </button>
        </div>
      </div>

      <div className="mt-5">
        <ErrorBanner message={error} />
        <div className="ds-card overflow-hidden">
          <table className="ds-table">
            <thead>
              <tr>
                <th className="w-[38%]">Subject</th>
                <th>Customer</th>
                <th>Priority</th>
                <th>Status</th>
                <th className="w-[72px] text-right">Open</th>
              </tr>
            </thead>
            <tbody>
              {tickets.map((ticket) => (
                <tr key={ticket.id}>
                  <td className="font-medium text-ink">{ticket.subject}</td>
                  <td className="text-muted">{ticket.customer_email}</td>
                  <td>
                    <PriorityTag priority={ticket.priority} />
                  </td>
                  <td>
                    <StatusTag status={ticket.status} />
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
              {tickets.length === 0 && (
                <tr>
                  <td colSpan="5">
                    <Empty>No tickets in this view.</Empty>
                  </td>
                </tr>
              )}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  )
}
