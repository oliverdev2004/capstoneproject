import { useState } from 'react'
import { useForm } from 'react-hook-form'
import { Navigate, useLocation, useNavigate } from 'react-router-dom'

import { errorMessage } from '../../api/client'
import { DropIcon } from '../../components/layout/DropIcon'
import { useAuth } from '../../hooks/useAuth'
import { HOME_PATH } from '../../lib/roles'

interface LoginForm {
  phone: string
  password: string
}

const inputClass =
  'w-full rounded-md border border-slate-300 px-3 py-2 outline-none focus:border-brand-600 focus:ring-2 focus:ring-brand-100 aria-invalid:border-brand-600'

export function Login() {
  const { user, login } = useAuth()
  const navigate = useNavigate()
  const location = useLocation()
  const [serverError, setServerError] = useState<string | null>(null)
  const {
    register,
    handleSubmit,
    formState: { errors, isSubmitting },
  } = useForm<LoginForm>()

  if (user) return <Navigate to={HOME_PATH[user.role]} replace />

  const onSubmit = handleSubmit(async ({ phone, password }) => {
    setServerError(null)
    try {
      const signedIn = await login(phone.trim(), password)
      // Go back to the page that sent us here, but only if this role may open it.
      const from = (location.state as { from?: string } | null)?.from
      const home = HOME_PATH[signedIn.role]
      navigate(from?.startsWith(home) ? from : home, { replace: true })
    } catch (error) {
      setServerError(errorMessage(error, 'Could not log in'))
    }
  })

  return (
    <main className="flex min-h-screen items-center justify-center px-4 py-12">
      <div className="w-full max-w-sm">
        <div className="mb-6 flex flex-col items-center gap-2 text-center">
          <span className="rounded-full bg-brand-100 p-3 text-brand-700">
            <DropIcon className="h-7 w-7" />
          </span>
          <h1 className="text-2xl font-semibold">Log in</h1>
          <p className="text-sm text-slate-500">Donors, hospital staff and administrators</p>
        </div>

        <form
          onSubmit={onSubmit}
          noValidate
          className="space-y-4 rounded-lg border border-slate-200 bg-white p-6 shadow-sm"
        >
          {serverError && (
            <p role="alert" className="rounded-md bg-brand-50 px-3 py-2 text-sm text-brand-700">
              {serverError}
            </p>
          )}

          <div>
            <label htmlFor="phone" className="mb-1 block text-sm font-medium">
              Phone number
            </label>
            <input
              id="phone"
              type="tel"
              inputMode="numeric"
              autoComplete="tel"
              placeholder="8 digits"
              aria-invalid={!!errors.phone}
              className={inputClass}
              {...register('phone', {
                required: 'Enter your phone number',
                pattern: { value: /^\s*\d{8}\s*$/, message: 'Phone numbers have 8 digits' },
              })}
            />
            {errors.phone && <p className="mt-1 text-sm text-brand-700">{errors.phone.message}</p>}
          </div>

          <div>
            <label htmlFor="password" className="mb-1 block text-sm font-medium">
              Password
            </label>
            <input
              id="password"
              type="password"
              autoComplete="current-password"
              aria-invalid={!!errors.password}
              className={inputClass}
              {...register('password', { required: 'Enter your password' })}
            />
            {errors.password && (
              <p className="mt-1 text-sm text-brand-700">{errors.password.message}</p>
            )}
          </div>

          <button
            type="submit"
            disabled={isSubmitting}
            className="w-full rounded-md bg-brand-600 px-4 py-2 font-medium text-white hover:bg-brand-700 disabled:opacity-60"
          >
            {isSubmitting ? 'Logging in…' : 'Log in'}
          </button>
        </form>
      </div>
    </main>
  )
}
