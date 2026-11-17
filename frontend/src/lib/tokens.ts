// Where the access and refresh tokens live between page loads.
//
// localStorage keeps the user signed in across tabs and reloads. The trade-off is that
// any script running on the page can read it, which is acceptable for this project but
// would call for httpOnly cookies in a production system.
import type { UserRole } from '../types'

const ACCESS_KEY = 'bds.access_token'
const REFRESH_KEY = 'bds.refresh_token'

export interface Tokens {
  access_token: string
  refresh_token: string
}

export function getAccessToken(): string | null {
  return localStorage.getItem(ACCESS_KEY)
}

export function getRefreshToken(): string | null {
  return localStorage.getItem(REFRESH_KEY)
}

export function saveTokens(tokens: Tokens): void {
  localStorage.setItem(ACCESS_KEY, tokens.access_token)
  localStorage.setItem(REFRESH_KEY, tokens.refresh_token)
}

export function clearTokens(): void {
  localStorage.removeItem(ACCESS_KEY)
  localStorage.removeItem(REFRESH_KEY)
}

export interface TokenClaims {
  sub: string
  role: UserRole
  exp: number
}

// Reads the claims of an access token without verifying it. Only the server can
// verify a token; the browser uses the role to pick which pages to show, and the
// server still checks the role on every request.
export function readClaims(token: string): TokenClaims | null {
  try {
    const payload = token.split('.')[1]
    const json = atob(payload.replace(/-/g, '+').replace(/_/g, '/'))
    return JSON.parse(json) as TokenClaims
  } catch {
    return null
  }
}
