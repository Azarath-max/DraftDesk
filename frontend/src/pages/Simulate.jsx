import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { api, sendInbound } from '../api'

const SECRET_KEY = 'draftdesk_inbound_secret'

export default function Simulate() {
  const [secret, setSecret] = useState('')
  const [ownerEmail, setOwnerEmail] = useState('')
  const [customerEmail, setCustomerEmail] = useState('customer@example.com')
  const [subject, setSubject] = useState('')
  const [body, setBody] = useState('')
  const [result, setResult] = useState(null)
  const [error, setError] = useState('')
  const [loading, setLoading] = useState(false)

  useEffect(() => {
    setSecret(sessionStorage.getItem(SECRET_KEY) || '')
    api
      .me()
      .then((user) => setOwnerEmail(user.email))
      .catch(() => {})
  }, [])

  async function submit(event) {
    event.preventDefault()
    setError('')
    setResult(null)
    setLoading(true)
    try {
      sessionStorage.setItem(SECRET_KEY, secret)
      const ticket = await sendInbound(
        {
          owner_email: ownerEmail,
          external_id: crypto.randomUUID(),
          customer_email: customerEmail,
          subject,
          body,
        },
        secret,
      )
      setResult(ticket)
      setSubject('')
      setBody('')
    } catch (err) {
      setError(err.message)
    } finally {
      setLoading(false)
    }
  }

  return (
    <div className="mx-auto max-w-[560px]">
      <p className="ds-eyebrow">Inbound</p>
      <h1 className="ds-title mt-1.5 font-serif">Simulate a customer email</h1>
      <p className="ds-subtitle">
        This page stands in for your email provider. In production the provider
        posts to the inbound webhook; here you post by hand.
      </p>

      <form onSubmit={submit} className="ds-card mt-5 p-5">
        <label className="block text-[11px] font-medium text-muted">
          Webhook secret
        </label>
        <input
          type="password"
          required
          value={secret}
          onChange={(event) => setSecret(event.target.value)}
          placeholder="INBOUND_WEBHOOK_SECRET"
          className="ds-input mt-1.5"
        />

        <div className="mt-4 grid grid-cols-2 gap-3">
          <div>
            <label className="block text-[11px] font-medium text-muted">
              Deliver to
            </label>
            <input
              type="email"
              required
              value={ownerEmail}
              onChange={(event) => setOwnerEmail(event.target.value)}
              placeholder="you@company.com"
              className="ds-input mt-1.5"
            />
          </div>
          <div>
            <label className="block text-[11px] font-medium text-muted">
              Customer email
            </label>
            <input
              type="email"
              required
              value={customerEmail}
              onChange={(event) => setCustomerEmail(event.target.value)}
              placeholder="customer@example.com"
              className="ds-input mt-1.5"
            />
          </div>
        </div>

        <label className="mt-4 block text-[11px] font-medium text-muted">
          Subject
        </label>
        <input
          type="text"
          required
          maxLength={200}
          value={subject}
          onChange={(event) => setSubject(event.target.value)}
          placeholder="Where is my order?"
          className="ds-input mt-1.5"
        />

        <label className="mt-4 block text-[11px] font-medium text-muted">
          Message
        </label>
        <textarea
          rows={4}
          required
          value={body}
          onChange={(event) => setBody(event.target.value)}
          placeholder="Hi, my order has not arrived yet…"
          className="ds-textarea mt-1.5"
        />

        {error && <div className="ds-error mt-4">{error}</div>}

        <button
          type="submit"
          disabled={loading}
          className="ds-btn-primary mt-5"
        >
          {loading ? 'Delivering…' : 'Deliver message'}
        </button>
      </form>

      {result && (
        <div className="ds-card mt-3 p-4">
          <p className="text-[12px] text-muted">
            Ticket #{result.id} created with status{' '}
            <span className="font-medium text-ink">{result.status}</span>.
          </p>
          <Link
            to={`/tickets/${result.id}`}
            className="ds-link mt-2 inline-block"
          >
            Open ticket
          </Link>
        </div>
      )}
    </div>
  )
}
