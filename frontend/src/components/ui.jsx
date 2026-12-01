const statusStyles = {
  new: 'ds-tag-new',
  triaged: 'ds-tag-triaged',
  awaiting_review: 'ds-tag-awaiting',
  approved: 'ds-tag-approved',
  rejected: 'ds-tag-rejected',
  sent: 'ds-tag-sent',
  resolved: 'ds-tag-resolved',
}

const statusLabels = {
  new: 'New',
  triaged: 'Triaged',
  awaiting_review: 'Awaiting review',
  approved: 'Approved',
  rejected: 'Rejected',
  sent: 'Sent',
  resolved: 'Resolved',
}

const priorityStyles = {
  low: 'text-faint',
  medium: 'text-muted',
  high: 'text-warn',
  urgent: 'text-danger',
}

const slaStyles = {
  on_track: 'ds-tag-on-track',
  at_risk: 'ds-tag-at-risk',
  breached: 'ds-tag-breached',
  met: 'ds-tag-met',
}

const slaLabels = {
  on_track: 'On track',
  at_risk: 'At risk',
  breached: 'Breached',
  met: 'Met',
}

export function StatusTag({ status }) {
  return (
    <span className={`ds-tag ${statusStyles[status] || 'ds-tag-new'}`}>
      {statusLabels[status] || status}
    </span>
  )
}

export function SLATag({ state }) {
  return (
    <span className={`ds-tag ${slaStyles[state] || 'ds-tag-on-track'}`}>
      {slaLabels[state] || state}
    </span>
  )
}

export function PriorityTag({ priority }) {
  if (!priority) return <span className="text-faint">—</span>
  return (
    <span className={`${priorityStyles[priority] || 'text-muted'} font-medium`}>
      <span className="ds-dot" />
      {priority}
    </span>
  )
}

export function KeyValue({ label, children }) {
  return (
    <div className="ds-kv">
      <dt>{label}</dt>
      <dd>{children}</dd>
    </div>
  )
}

export function ErrorBanner({ message }) {
  if (!message) return null
  return <div className="ds-error">{message}</div>
}

export function Empty({ children }) {
  return <div className="ds-empty">{children}</div>
}
