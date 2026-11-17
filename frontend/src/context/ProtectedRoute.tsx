import { Navigate, Outlet, useLocation } from 'react-router-dom'

import { useAuth } from '../hooks/useAuth'
import { HOME_PATH } from '../lib/roles'
import type { UserRole } from '../types'

// Renders the nested routes only for a signed-in user with one of the allowed roles.
// A signed-out visitor goes to /login and comes back here afterwards; a signed-in user
// with another role goes to their own home page.
//
// This only decides which pages to show. The API checks the role on every request,
// so hiding a page is not what keeps the data safe.
export function ProtectedRoute({ roles }: { roles: UserRole[] }) {
  const { user } = useAuth()
  const location = useLocation()

  if (!user) {
    return <Navigate to="/login" replace state={{ from: location.pathname }} />
  }
  if (!roles.includes(user.role)) {
    return <Navigate to={HOME_PATH[user.role]} replace />
  }
  return <Outlet />
}
