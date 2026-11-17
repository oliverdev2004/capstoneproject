import { createContext } from 'react'

import type { UserRole } from '../types'

export interface AuthUser {
  id: string
  role: UserRole
}

export interface AuthState {
  user: AuthUser | null
  login: (phone: string, password: string) => Promise<AuthUser>
  logout: () => void
}

// Kept apart from AuthProvider so that file only exports a component, which React's
// fast refresh needs during development.
export const AuthContext = createContext<AuthState | null>(null)
