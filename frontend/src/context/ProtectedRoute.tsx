import { Navigate, Outlet, useLocation } from 'react-router-dom'

import { useAuth } from '../hooks/useAuth'
import { HOME_PATH } from '../lib/roles'
import type { UserRole } from '../types'

// Shows the nested routes only to signed-in users with an allowed role; others go to
// /login or their own home page.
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
