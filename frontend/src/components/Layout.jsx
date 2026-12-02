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
                <path
                  d="M10 6.5h6.2L21.5 11.8V24.5a1 1 0 0 1-1 1H10a1 1 0 0 1-1-1V7.5a1 1 0 0 1 1-1Z"
                  fill="#faf9f7"
                />
                <path d="M16.2 6.5 21.5 11.8 H16.2 Z" fill="#181816" />
                <path
                  d="M12 18.2l2.3 2.3 4.2-4.6"
                  fill="none"
                  stroke="#181816"
                  strokeWidth="2.1"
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
