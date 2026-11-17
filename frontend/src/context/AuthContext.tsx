import { useCallback, useEffect, useMemo, useState, type ReactNode } from 'react'

import { api, setSessionExpiredHandler } from '../api/client'
import { clearTokens, getAccessToken, readClaims, saveTokens } from '../lib/tokens'
import type { TokenResponse } from '../types'
import { AuthContext, type AuthUser } from './auth'

// Who is signed in, according to the stored access token. An expired access token
// still counts: the API client renews it on the first call, and if that fails the
// session-expired handler below signs the user out.
function userFromStoredToken(): AuthUser | null {
  const token = getAccessToken()
  const claims = token ? readClaims(token) : null
  return claims ? { id: claims.sub, role: claims.role } : null
}

export function AuthProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<AuthUser | null>(userFromStoredToken)

  useEffect(() => {
    // ProtectedRoute sends the user to /login as soon as user becomes null.
    setSessionExpiredHandler(() => setUser(null))
  }, [])

  const login = useCallback(async (phone: string, password: string) => {
    const { data } = await api.post<TokenResponse>('/auth/login', { phone, password })
    saveTokens(data)
    const next = userFromStoredToken()
    if (!next) throw new Error('The server returned an unreadable token')
    setUser(next)
    return next
  }, [])

  const logout = useCallback(() => {
    clearTokens()
    setUser(null)
  }, [])

  const value = useMemo(() => ({ user, login, logout }), [user, login, logout])
  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>
}
