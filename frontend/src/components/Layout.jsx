import { NavLink, Outlet, useNavigate } from 'react-router-dom'
import { clearToken } from '../api'

const navClass = ({ isActive }) =>
  `inline-flex h-14 items-center border-b text-[12px] transition-colors ${
    isActive
      ? 'border-ink font-medium text-ink'
      : 'border-transparent text-muted hover:text-ink'
  }`

export default function Layout() {
  const navigate = useNavigate()

  function logout() {
    clearToken()
    navigate('/login')
  }

  return (
    <div className="ds-shell">
      <header className="ds-header">
        <div className="ds-container flex h-14 items-center justify-between">
          <div className="flex items-center gap-8">
            <div className="flex items-center gap-2.5">
              <svg
                className="h-6 w-6"
                viewBox="0 0 32 32"
                aria-hidden="true"
              >
                <rect width="32" height="32" rx="7" fill="#181816" />
                <rect
                  x="18.6"
                  y="6.5"
                  width="3"
                  height="18.5"
                  rx="1.5"
                  fill="#faf9f7"
                />
                <circle cx="14" cy="18.6" r="6.4" fill="#faf9f7" />
                <path
                  d="M10.8 18.4l2.1 2.1 4.3-4.8"
                  fill="none"
                  stroke="#181816"
                  strokeWidth="2"
                  strokeLinecap="round"
                  strokeLinejoin="round"
                />
              </svg>
              <span className="ds-brand">DraftDesk</span>
            </div>
            <nav className="flex items-center gap-6">
              <NavLink to="/dashboard" className={navClass}>
                Overview
              </NavLink>
              <NavLink to="/tickets" className={navClass}>
                Inbox
              </NavLink>
              <NavLink to="/knowledge" className={navClass}>
                Knowledge
              </NavLink>
            </nav>
          </div>
          <button onClick={logout} className="ds-btn-quiet">
            Log out
          </button>
        </div>
      </header>
      <main className="ds-container py-6">
        <Outlet />
      </main>
    </div>
  )
}
