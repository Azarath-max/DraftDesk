import { useEffect, useState } from 'react'
import { NavLink, Outlet, useNavigate } from 'react-router-dom'
import { api, clearToken } from '../api'
import Brand from './Brand'

const navClass = ({ isActive }) =>
  `inline-flex h-14 items-center border-b text-[12px] transition-colors ${
    isActive
      ? 'border-ink font-medium text-ink'
      : 'border-transparent text-muted hover:text-ink'
  }`

export default function Layout() {
  const navigate = useNavigate()
  const [me, setMe] = useState(null)

  useEffect(() => {
    api
      .me()
      .then(setMe)
      .catch(() => {
        // A 401 already redirects to /login; anything else still renders the shell.
      })
  }, [])

  function logout() {
    clearToken()
    navigate('/login')
  }

  return (
    <div className="ds-shell">
      <header className="ds-header">
        <div className="ds-container flex h-14 items-center justify-between">
          <div className="flex items-center gap-4 sm:gap-8">
            <Brand />
            <nav className="flex items-center gap-4 sm:gap-6">
              <NavLink to="/dashboard" className={navClass}>
                Overview
              </NavLink>
              <NavLink to="/tickets" className={navClass}>
                Inbox
              </NavLink>
              <NavLink to="/knowledge" className={navClass}>
                Knowledge
              </NavLink>
              {me?.is_admin && (
                <NavLink to="/performance" className={navClass}>
                  Team
                </NavLink>
              )}
            </nav>
          </div>
          <div className="flex items-center gap-3">
            {me?.email && (
              <span className="hidden items-center gap-2 text-[11px] text-muted sm:flex">
                {me.email}
                {me.is_admin && <span className="ds-tag ds-tag-approved">Admin</span>}
              </span>
            )}
            <button onClick={logout} className="ds-btn-quiet">
              Log out
            </button>
          </div>
        </div>
      </header>
      <main className="ds-container py-6">
        <Outlet />
      </main>
    </div>
  )
}
