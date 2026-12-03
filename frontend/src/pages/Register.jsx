import { useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { api, markReturning, setToken } from '../api'
import AuthShell from '../components/AuthShell'

export default function Register() {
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
      await api.register(email, password)
      markReturning()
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
    <AuthShell>
      <form onSubmit={submit} className="ds-card p-6 sm:p-7">
        <p className="ds-eyebrow">Start here</p>
        <h1 className="ds-title mt-2 font-serif">Create your workspace</h1>
        <p className="ds-subtitle">
          Set up an account, add your policies, and let the queue begin.
        </p>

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
          minLength={8}
          autoComplete="new-password"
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
          {loading ? 'Creating…' : 'Create account'}
        </button>

        <p className="ds-note mt-5 text-center">
          Already have an account?{' '}
          <Link to="/login" className="ds-link">
            Sign in
          </Link>
        </p>
      </form>
    </AuthShell>
  )
}
