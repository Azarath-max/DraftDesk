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
              <span className="flex h-6 w-6 items-center justify-center rounded-[4px] bg-ink font-serif text-[12px] font-semibold text-white">
                D
              </span>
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
