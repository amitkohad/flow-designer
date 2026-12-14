import { NavLink, Outlet } from 'react-router-dom'
import { WORKSPACE_LABEL } from '../api'
import './AppShell.css'

const NAV = [
  { to: '/flows', label: 'Flows', end: true },
  { to: '/runs', label: 'Runs' },
  { to: '/approvals', label: 'Approvals' },
  { to: '/schedules', label: 'Schedules' },
  { to: '/connectors', label: 'Connectors' },
] as const

export function AppShell() {
  return (
    <div className="app-shell">
      <aside className="sidebar" aria-label="Primary">
        <div className="sidebar-brand">
          <span className="sidebar-mark" aria-hidden="true" />
          <span className="sidebar-wordmark">Flowforge</span>
        </div>
        <nav className="sidebar-nav">
          {NAV.map((item) => (
            <NavLink
              key={item.to}
              to={item.to}
              end={'end' in item ? item.end : false}
              className={({ isActive }) =>
                isActive ? 'nav-item nav-item-active' : 'nav-item'
              }
            >
              {item.label}
            </NavLink>
          ))}
        </nav>
        <div className="sidebar-user">
          <span className="avatar" aria-hidden="true">
            PS
          </span>
          <div>
            <p className="user-name">Priya Shah</p>
            <p className="user-role">Editor · Publisher · Operator</p>
          </div>
        </div>
      </aside>

      <div className="shell-main">
        <header className="topbar">
          <div className="workspace">
            <span className="avatar avatar-sm" aria-hidden="true">
              AO
            </span>
            <span>{WORKSPACE_LABEL}</span>
          </div>
          <div className="env-badge">
            <span className="env-dot" aria-hidden="true" />
            Prod
          </div>
        </header>
        <Outlet />
      </div>
    </div>
  )
}
