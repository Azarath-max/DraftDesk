import { useEffect, useState } from 'react'
import { api } from '../api'
import { Empty, ErrorBanner } from '../components/ui'

const STATUS_STYLES = {
  pending: 'border-[#e7d9b9] bg-[#fbf6e9] text-warn',
  approved: 'border-[#cfe0d3] bg-[#f1f7f2] text-accent',
  rejected: 'border-[#e6cac6] bg-[#fbf1f0] text-danger',
}

const STATUS_LABELS = {
  pending: 'Pending review',
  approved: 'Approved',
  rejected: 'Rejected',
}

const SOURCE_LABELS = {
  manual: 'Manual',
  pdf: 'PDF',
  docx: 'Word',
  xlsx: 'Excel',
  link: 'Link',
}

const MODES = [
  { id: 'manual', label: 'Manual text' },
  { id: 'file', label: 'Upload file' },
  { id: 'link', label: 'Import link' },
]

function StatusBadge({ status }) {
  return (
    <span
      className={`ds-tag ${STATUS_STYLES[status] || 'ds-tag-new'}`}
    >
      {STATUS_LABELS[status] || status}
    </span>
  )
}

function SourceBadge({ source }) {
  return (
    <span className="ds-tag border-hairline bg-canvas text-muted">
      {SOURCE_LABELS[source] || source}
    </span>
  )
}

export default function Knowledge() {
  const [documents, setDocuments] = useState([])
  const [me, setMe] = useState(null)
  const [mode, setMode] = useState('manual')
  const [title, setTitle] = useState('')
  const [content, setContent] = useState('')
  const [url, setUrl] = useState('')
  const [file, setFile] = useState(null)
  const [error, setError] = useState('')
  const [saving, setSaving] = useState(false)
  const [busyId, setBusyId] = useState(null)

  async function load() {
    try {
      const [data, user] = await Promise.all([
        api.knowledge({ limit: 100 }),
        me ? Promise.resolve(me) : api.me(),
      ])
      setDocuments(data.items)
      setMe(user)
      setError('')
    } catch (err) {
      setError(err.message)
    }
  }

  useEffect(() => {
    load()
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [])

  function resetForm() {
    setTitle('')
    setContent('')
    setUrl('')
    setFile(null)
  }

  async function submit(event) {
    event.preventDefault()
    setSaving(true)
    setError('')
    try {
      if (mode === 'manual') {
        await api.addKnowledge({ title, content })
      } else if (mode === 'file') {
        if (!file) throw new Error('Choose a PDF, Word, or Excel file to upload.')
        const formData = new FormData()
        formData.append('file', file)
        if (title.trim()) formData.append('title', title.trim())
        await api.importKnowledgeFile(formData)
      } else {
        await api.importKnowledgeLink({
          url: url.trim(),
          title: title.trim() || null,
        })
      }
      resetForm()
      await load()
    } catch (err) {
      setError(err.message)
    } finally {
      setSaving(false)
    }
  }

  async function runAction(id, action) {
    setBusyId(id)
    setError('')
    try {
      await action()
      await load()
    } catch (err) {
      setError(err.message)
    } finally {
      setBusyId(null)
    }
  }

  const isAdmin = !!me?.is_admin
  const pendingCount = documents.filter((doc) => doc.status === 'pending').length

  return (
    <div>
      <p className="ds-eyebrow">Knowledge</p>
      <h1 className="ds-title mt-1.5 font-serif">Source of truth</h1>
      <p className="ds-subtitle">
        Approved documents are shared across the team. Member submissions need admin
        approval before triage can cite them.
      </p>

      <div className="mt-5">
        <ErrorBanner message={error} />
      </div>

      <form onSubmit={submit} className="ds-card ds-card-pad">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <p className="ds-section-title">Add to knowledge base</p>
            <p className="mt-1 text-[11px] text-faint">
              {isAdmin
                ? 'Admin additions are approved immediately.'
                : 'Your submission will be pending until an admin approves it.'}
            </p>
          </div>
          <div className="flex flex-wrap gap-2">
            {MODES.map((item) => (
              <button
                key={item.id}
                type="button"
                onClick={() => setMode(item.id)}
                className={mode === item.id ? 'ds-btn-primary' : 'ds-btn-secondary'}
              >
                {item.label}
              </button>
            ))}
          </div>
        </div>

        <div className="mt-4 space-y-3">
          <input
            value={title}
            onChange={(event) => setTitle(event.target.value)}
            placeholder={
              mode === 'manual'
                ? 'Title, e.g. Refund policy'
                : 'Optional title (defaults to file name or page title)'
            }
            required={mode === 'manual'}
            className="ds-input"
          />

          {mode === 'manual' && (
            <textarea
              value={content}
              onChange={(event) => setContent(event.target.value)}
              placeholder="Paste the policy or answer text here…"
              required
              rows={4}
              className="ds-textarea"
            />
          )}

          {mode === 'file' && (
            <div className="space-y-2">
              <input
                type="file"
                accept=".pdf,.docx,.xlsx"
                onChange={(event) => setFile(event.target.files?.[0] || null)}
                className="block w-full text-[12px] text-muted file:mr-3 file:rounded-md file:border file:border-hairline file:bg-canvas file:px-3 file:py-1.5 file:text-[12px] file:font-medium file:text-ink hover:file:bg-surface"
              />
              <p className="text-[11px] text-faint">
                Supported: PDF, Word (.docx), Excel (.xlsx). Max 10 MB.
              </p>
            </div>
          )}

          {mode === 'link' && (
            <div className="space-y-2">
              <input
                type="url"
                value={url}
                onChange={(event) => setUrl(event.target.value)}
                placeholder="https://example.com/policy"
                required
                className="ds-input"
              />
              <p className="text-[11px] text-faint">
                Public http(s) pages only. DraftDesk extracts readable page text.
              </p>
            </div>
          )}
        </div>

        <div className="mt-4 flex items-center justify-between gap-3">
          <span className="text-[10px] text-faint">
            {mode === 'manual' ? 'Embedded on save' : 'Extracted text is embedded on save'}
          </span>
          <button type="submit" disabled={saving} className="ds-btn-primary">
            {saving ? 'Saving…' : mode === 'manual' ? 'Add document' : 'Import source'}
          </button>
        </div>
      </form>

      <div className="mt-5 flex items-center justify-between">
        <p className="ds-section-title">Documents</p>
        <span className="text-[10px] text-faint">
          {documents.length} total{isAdmin ? ` · ${pendingCount} pending` : ''}
        </span>
      </div>

      <div className="mt-2 space-y-2">
        {documents.map((doc) => {
          const busy = busyId === doc.id
          return (
            <article key={doc.id} className="ds-card ds-card-pad">
              <div className="flex items-start justify-between gap-4">
                <div className="min-w-0 flex-1">
                  <div className="flex flex-wrap items-center gap-2">
                    <h3 className="text-[13px] font-medium text-ink">{doc.title}</h3>
                    <StatusBadge status={doc.status} />
                    <SourceBadge source={doc.source_type} />
                  </div>
                  <p className="mt-1 text-[11px] text-faint">
                    Submitted by {doc.owner_email}
                    {doc.source_filename ? ` · ${doc.source_filename}` : ''}
                    {doc.source_url ? (
                      <>
                        {' · '}
                        <a
                          href={doc.source_url}
                          target="_blank"
                          rel="noreferrer"
                          className="underline decoration-[#c9c5bc] underline-offset-2 hover:text-ink"
                        >
                          Source link
                        </a>
                      </>
                    ) : (
                      ''
                    )}
                  </p>
                  <p className="mt-2 whitespace-pre-wrap text-[12px] leading-5 text-muted">
                    {doc.content}
                  </p>
                </div>

                <div className="flex shrink-0 items-center gap-2">
                  {isAdmin && doc.status === 'pending' && (
                    <>
                      <button
                        type="button"
                        disabled={busy}
                        onClick={() => runAction(doc.id, () => api.approveKnowledge(doc.id))}
                        className="ds-btn-secondary"
                      >
                        Approve
                      </button>
                      <button
                        type="button"
                        disabled={busy}
                        onClick={() => runAction(doc.id, () => api.rejectKnowledge(doc.id))}
                        className="ds-btn-quiet text-danger hover:text-danger"
                      >
                        Reject
                      </button>
                    </>
                  )}
                  {isAdmin && (
                    <button
                      type="button"
                      disabled={busy}
                      onClick={() => runAction(doc.id, () => api.deleteKnowledge(doc.id))}
                      className="shrink-0 text-[11px] text-danger hover:underline disabled:opacity-50"
                    >
                      Delete
                    </button>
                  )}
                </div>
              </div>
            </article>
          )
        })}

        {documents.length === 0 && (
          <div className="ds-card">
            <Empty>No documents yet. Add one above.</Empty>
          </div>
        )}
      </div>
    </div>
  )
}