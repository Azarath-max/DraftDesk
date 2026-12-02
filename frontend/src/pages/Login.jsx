import { useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { api, setToken } from '../api'

export default function Login() {
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [error, setError] = useState('')
  const [loading, setLoading] = useState(false)
  const navigate = useNavigate()

  async function submit(event) {
    event.preventDefault()
    setError('')
    setLoading(true)
    try {
      const data = await api.login(email, password)
      setToken(data.access_token)
      navigate('/tickets')
    } catch (err) {
      setError(err.message)
    } finally {
      setLoading(false)
    }
  }

  return (
    <div className="ds-shell flex min-h-screen items-center justify-center px-5">
      <form onSubmit={submit} className="ds-card w-full max-w-[360px] p-6">
        <p className="ds-eyebrow">Secure workspace</p>
        <h1 className="ds-title mt-2 font-serif">Sign in</h1>
        <p className="ds-subtitle">AI drafts. Human decides.</p>

        <label className="mt-6 block text-[11px] font-medium text-muted">
          Email
        </label>
        <input
          type="email"
          required
          autoComplete="email"
          value={email}
          onChange={(event) => setEmail(event.target.value)}
          placeholder="you@company.com"
          className="ds-input mt-1.5"
        />

        <label className="mt-4 block text-[11px] font-medium text-muted">
          Password
        </label>
        <input
          type="password"
          required
          autoComplete="current-password"
          value={password}
          onChange={(event) => setPassword(event.target.value)}
          placeholder="••••••••"
          className="ds-input mt-1.5"
        />

        {error && <div className="ds-error mt-4 mb-0">{error}</div>}

        <button
          type="submit"
          disabled={loading}
          className="ds-btn-primary mt-6 w-full"
        >
          {loading ? 'Signing in…' : 'Sign in'}
        </button>

        <p className="ds-note mt-5 text-center">
          Drafts stay in review until an agent approves them.
        </p>
        <p className="mt-4 text-center text-[12px] text-muted">
          New here?{' '}
          <Link to="/register" className="underline">
            Create an account
          </Link>
        </p>
      </form>
    </div>
  )
}
