import { useEffect, useState } from 'react'
import { api } from '../api'
import { Empty, ErrorBanner } from '../components/ui'

export default function Knowledge() {
  const [documents, setDocuments] = useState([])
  const [title, setTitle] = useState('')
  const [content, setContent] = useState('')
  const [error, setError] = useState('')
  const [saving, setSaving] = useState(false)

  async function load() {
    try {
      const data = await api.knowledge({ limit: 100 })
      setDocuments(data.items)
      setError('')
    } catch (err) {
      setError(err.message)
    }
  }

  useEffect(() => {
    load()
  }, [])

  async function add(event) {
    event.preventDefault()
    setSaving(true)
    setError('')
    try {
      await api.addKnowledge({ title, content })
      setTitle('')
      setContent('')
      await load()
    } catch (err) {
      setError(err.message)
    } finally {
      setSaving(false)
    }
  }

  async function remove(id) {
    try {
      await api.deleteKnowledge(id)
      await load()
    } catch (err) {
      setError(err.message)
    }
  }

  return (
    <div>
      <p className="ds-eyebrow">Knowledge</p>
      <h1 className="ds-title mt-1.5 font-serif">Source of truth</h1>
      <p className="ds-subtitle">
        DraftDesk searches these documents and cites them when drafting replies.
      </p>

      <div className="mt-5">
        <ErrorBanner message={error} />
      </div>

      <form onSubmit={add} className="ds-card ds-card-pad">
        <div className="flex items-center justify-between gap-3">
          <p className="ds-section-title">Add document</p>
          <span className="text-[10px] text-faint">Embedded on save</span>
        </div>
        <div className="mt-3 grid gap-3 md:grid-cols-[minmax(0,1fr)_auto]">
          <div className="space-y-3">
            <input
              value={title}
              onChange={(event) => setTitle(event.target.value)}
              placeholder="Title, e.g. Refund policy"
              required
              className="ds-input"
            />
            <textarea
              value={content}
              onChange={(event) => setContent(event.target.value)}
              placeholder="Paste the policy or answer text here…"
              required
              rows={3}
              className="ds-textarea"
            />
          </div>
          <button
            type="submit"
            disabled={saving}
            className="ds-btn-primary self-end"
          >
            {saving ? 'Embedding…' : 'Add document'}
          </button>
        </div>
      </form>

      <div className="mt-5 flex items-center justify-between">
        <p className="ds-section-title">Documents</p>
        <span className="text-[10px] text-faint">{documents.length} total</span>
      </div>
      <div className="mt-2 space-y-2">
        {documents.map((doc) => (
          <article key={doc.id} className="ds-card ds-card-pad">
            <div className="flex items-start justify-between gap-4">
              <div className="min-w-0">
                <h3 className="text-[13px] font-medium text-ink">{doc.title}</h3>
                <p className="mt-1.5 whitespace-pre-wrap text-[12px] leading-5 text-muted">
                  {doc.content}
                </p>
              </div>
              <button
                onClick={() => remove(doc.id)}
                className="shrink-0 text-[11px] text-danger hover:underline"
              >
                Delete
              </button>
            </div>
          </article>
        ))}
        {documents.length === 0 && (
          <div className="ds-card">
            <Empty>No documents yet. Add one above.</Empty>
          </div>
        )}
      </div>
    </div>
  )
}
