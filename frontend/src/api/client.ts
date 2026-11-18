// The one axios instance every API call goes through.
//
// - Adds the access token to each request.
// - On a 401, swaps the refresh token for a new pair at /auth/refresh and retries the
//   request once. Calls that fail together share a single refresh, and a call that
//   fails after a refresh already happened just retries with the new token.
// - If the refresh fails too, clears the tokens and tells the app the session ended.
import axios, { AxiosError, type InternalAxiosRequestConfig } from 'axios'

import type { TokenResponse } from '../types'
import { clearTokens, getAccessToken, getRefreshToken, saveTokens } from '../lib/tokens'

const baseURL = import.meta.env.VITE_API_URL ?? '/api'

export const api = axios.create({ baseURL })

api.interceptors.request.use((config) => {
  const token = getAccessToken()
  if (token) config.headers.Authorization = `Bearer ${token}`
  return config
})

// Called when the session cannot be renewed. AuthContext registers a handler that
// resets its state and sends the user to the login page.
let onSessionExpired: () => void = () => {}

export function setSessionExpiredHandler(handler: () => void): void {
  onSessionExpired = handler
}

let refreshInFlight: Promise<string> | null = null

async function refreshAccessToken(): Promise<string> {
  const refreshToken = getRefreshToken()
  if (!refreshToken) throw new Error('No refresh token')
  // Plain axios, not `api`, so a 401 here does not trigger another refresh.
  const { data } = await axios.post<TokenResponse>(`${baseURL}/auth/refresh`, {
    refresh_token: refreshToken,
  })
  saveTokens(data)
  return data.access_token
}

type RetriableConfig = InternalAxiosRequestConfig & { _retried?: boolean }

api.interceptors.response.use(
  (response) => response,
  async (error: AxiosError) => {
    const original = error.config as RetriableConfig | undefined
    const isAuthCall = original?.url?.startsWith('/auth/')

    if (error.response?.status !== 401 || !original || original._retried || isAuthCall) {
      throw error
    }
    original._retried = true

    // A request sent with an older token can fail after another call already refreshed
    // it. Retry with the current token instead of refreshing a second time.
    const sentToken = String(original.headers.Authorization ?? '').replace(/^Bearer /, '')
    const currentToken = getAccessToken()
    if (currentToken && currentToken !== sentToken) {
      original.headers.Authorization = `Bearer ${currentToken}`
      return api(original)
    }

    try {
      refreshInFlight ??= refreshAccessToken().finally(() => {
        refreshInFlight = null
      })
      const accessToken = await refreshInFlight
      original.headers.Authorization = `Bearer ${accessToken}`
      return api(original)
    } catch {
      clearTokens()
      onSessionExpired()
      throw error
    }
  },
)

// The message to show for a failed call: FastAPI's `detail` when there is one.
export function errorMessage(error: unknown, fallback = 'Something went wrong'): string {
  if (axios.isAxiosError(error)) {
    const detail = (error.response?.data as { detail?: unknown } | undefined)?.detail
    if (typeof detail === 'string') return detail
    // Validation errors (422) arrive as a list of { loc, msg }.
    if (Array.isArray(detail) && detail.length > 0) {
      return detail.map((d: { msg?: string }) => d.msg).filter(Boolean).join('. ')
    }
    if (!error.response) return 'Cannot reach the server'
  }
  return fallback
}
