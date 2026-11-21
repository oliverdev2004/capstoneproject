import { NavLink, Outlet } from 'react-router-dom'

import { HOME_PATH } from '../../lib/roles'

const TABS = [
  { to: HOME_PATH.super_admin, label: 'Hospitals', end: true },
  { to: `${HOME_PATH.super_admin}/donors`, label: 'Donors', end: false },
]

// Tabs across the super admin's pages.
export function AdminLayout() {
  return (
    <div className="space-y-6">
      <nav aria-label="Admin pages" className="flex gap-1 border-b border-slate-200">
        {TABS.map((tab) => (
          <NavLink
            key={tab.to}
            to={tab.to}
            end={tab.end}
            className={({ isActive }) =>
              `-mb-px border-b-2 px-3 py-2 text-sm font-medium ${
                isActive
                  ? 'border-brand-600 text-brand-700'
                  : 'border-transparent text-slate-500 hover:text-slate-800'
              }`
            }
          >
            {tab.label}
          </NavLink>
        ))}
      </nav>
      <Outlet />
    </div>
  )
}
