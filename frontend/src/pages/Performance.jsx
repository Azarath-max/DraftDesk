import { useEffect, useState } from 'react'
import { api } from '../api'
import { Empty, ErrorBanner } from '../components/ui'

const statusLabels = {
  new: 'new',
  triaged: 'triaged',
  awaiting_review: 'awaiting review',
  approved: 'approved',
  rejected: 'rejected',
  sent: 'sent',
  resolved: 'resolved',
}

function count(map, key) {
  return map?.[key] ?? 0
}

function statusMix(byStatus = {}) {
  const parts = Object.entries(byStatus).map(
    ([status, total]) => `${statusLabels[status] || status} ${total}`,
  )
  return parts.length ? parts.join(' · ') : '—'
}

export default function Performance() {
  const [me, setMe] = useState(null)
  const [rows, setRows] = useState([])
  const [error, setError] = useState('')
  const [loading, setLoading] = useState(true)
  const [reload, setReload] = useState(0)

  useEffect(() => {
    let cancelled = false
    setLoading(true)

    async function load() {
      try {
        const profile = await api.me()
        const data = profile.is_admin
          ? await api.allPerformance()
          : [await api.performance(profile.id)]
        if (cancelled) return
        setMe(profile)
        setRows(data)
        setError('')
      } catch (err) {
        if (!cancelled) setError(err.message)
      } finally {
        if (!cancelled) setLoading(false)
      }
    }

    load()
    return () => {
      cancelled = true
    }
  }, [reload])

  const isAdmin = Boolean(me?.is_admin)
  const totals = rows.reduce(
    (acc, row) => {
      acc.tickets += row.total_tickets
      acc.approved += count(row.by_action, 'approved')
      acc.edits += count(row.by_action, 'draft_edited')
      acc.triaged += count(row.by_action, 'triaged')
      return acc
    },
    { tickets: 0, approved: 0, edits: 0, triaged: 0 },
  )

  const metrics = [
    [isAdmin ? 'Team members' : 'Account', rows.length, 'visible to you'],
    ['Tickets', totals.tickets, 'owned by this view'],
    ['Approved', totals.approved, 'human decisions'],
    ['Draft edits', totals.edits, 'AI text corrected'],
  ]

  return (
    <div>
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <p className="ds-eyebrow">{isAdmin ? 'Team' : 'Account'}</p>
          <h1 className="ds-title mt-1.5 font-serif">Performance</h1>
          <p className="ds-subtitle">
            {isAdmin
              ? 'Every account, counted from audit events and ticket ownership.'
              : 'Your own activity, counted from audit events and ticket ownership.'}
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

      {loading ? (
        <p className="text-[12px] text-muted">Loading…</p>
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

          {!isAdmin && (
            <div className="ds-card ds-card-pad mt-4">
              <p className="ds-section-title">Team view is admin-only</p>
              <p className="mt-2 text-[11px] leading-5 text-muted">
                You are seeing only your account. An admin can open this page to
                compare every employee side by side.
              </p>
            </div>
          )}

          <section className="ds-card mt-4 overflow-hidden">
            <div className="flex items-center justify-between gap-3 border-b border-hairline px-4 py-3">
              <p className="ds-section-title">
                {isAdmin ? 'All accounts' : 'Your account'}
              </p>
              <span className="text-[10px] text-faint">
                Counts update from audit events · no separate counters
              </span>
            </div>
            <div className="overflow-x-auto">
              <table className="ds-table">
                <thead>
                  <tr>
                    <th className="min-w-[220px]">Member</th>
                    <th className="text-right">Tickets</th>
                    <th className="text-right">Triaged</th>
                    <th className="text-right">Draft edits</th>
                    <th className="text-right">Approved</th>
                    <th className="text-right">Rejected</th>
                    <th className="min-w-[180px]">Status mix</th>
                  </tr>
                </thead>
                <tbody>
                  {rows.map((row) => (
                    <tr key={row.user_id}>
                      <td>
                        <div className="flex items-center gap-2">
                          <span className="font-medium text-ink">
                            {row.email}
                          </span>
                          {row.user_id === me?.id && (
                            <span className="ds-tag ds-tag-new">You</span>
                          )}
                          {row.is_admin && (
                            <span className="ds-tag ds-tag-approved">Admin</span>
                          )}
                        </div>
                      </td>
                      <td className="text-right tabular-nums">
                        {row.total_tickets}
                      </td>
                      <td className="text-right tabular-nums">
                        {count(row.by_action, 'triaged')}
                      </td>
                      <td className="text-right tabular-nums">
                        {count(row.by_action, 'draft_edited')}
                      </td>
                      <td className="text-right tabular-nums text-accent">
                        {count(row.by_action, 'approved')}
                      </td>
                      <td className="text-right tabular-nums text-danger">
                        {count(row.by_action, 'rejected')}
                      </td>
                      <td className="text-[11px] text-muted">
                        {statusMix(row.by_status)}
                      </td>
                    </tr>
                  ))}
                  {rows.length === 0 && (
                    <tr>
                      <td colSpan="7">
                        <Empty>No performance data yet.</Empty>
                      </td>
                    </tr>
                  )}
                </tbody>
              </table>
            </div>
          </section>
        </>
      )}
    </div>
  )
}
