import { NavLink, Outlet } from 'react-router-dom'

const TABS = [
  { to: '/hospital', label: 'Dashboard', end: true },
  { to: '/hospital/patients', label: 'Patients', end: false },
  { to: '/hospital/matching', label: 'Run matching', end: false },
]

// Tabs across the hospital pages. A request's detail page opens from the dashboard and
// has no tab of its own.
export function HospitalLayout() {
  return (
    <div className="space-y-6">
      <nav aria-label="Hospital pages" className="flex gap-1 border-b border-slate-200">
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
