import { Link, Outlet } from 'react-router-dom'

import { useAuth } from '../../hooks/useAuth'
import { HOME_PATH, ROLE_LABEL } from '../../lib/roles'
import { DropIcon } from './DropIcon'

// Header with the signed-in role and a log-out button, above the page content.
export function AppLayout() {
  const { user, logout } = useAuth()

  return (
    <div className="min-h-screen">
      <header className="border-b border-slate-200 bg-white">
        <div className="mx-auto flex max-w-5xl items-center justify-between gap-4 px-4 py-3">
          <Link
            to={user ? HOME_PATH[user.role] : '/'}
            className="flex items-center gap-2 font-semibold text-brand-700"
          >
            <DropIcon />
            Blood Donor System
          </Link>
          {user && (
            <div className="flex items-center gap-3 text-sm">
              <span className="hidden text-slate-500 sm:inline">{ROLE_LABEL[user.role]}</span>
              <button
                type="button"
                onClick={logout}
                className="rounded-md border border-slate-300 px-3 py-1.5 font-medium text-slate-700 hover:bg-slate-100"
              >
                Log out
              </button>
            </div>
          )}
        </div>
      </header>
      <main className="mx-auto max-w-5xl px-4 py-8">
        <Outlet />
      </main>
    </div>
  )
}
