import { useState } from 'react'
import { useForm } from 'react-hook-form'
import { Link, Navigate, useLocation } from 'react-router-dom'

import { errorMessage } from '../../api/client'
import { DropIcon } from '../../components/layout/DropIcon'
import { useAuth } from '../../hooks/useAuth'
import {
  alertClass,
  fieldErrorClass,
  inputClass,
  labelClass,
  primaryButtonClass,
} from '../../lib/formStyles'
import { HOME_PATH } from '../../lib/roles'

interface LoginForm {
  phone: string
  password: string
}

export function Login() {
  const { user, login } = useAuth()
  const location = useLocation()
  const [serverError, setServerError] = useState<string | null>(null)
  const {
    register,
    handleSubmit,
    formState: { errors, isSubmitting },
  } = useForm<LoginForm>()

  // Once signed in (here, after login() below sets the user), go back to the page that
  // sent us here, but only if it belongs to this role; otherwise go to the role's home.
  if (user) {
    const from = (location.state as { from?: string } | null)?.from
    const home = HOME_PATH[user.role]
    const ownPage = from === home || from?.startsWith(`${home}/`)
    return <Navigate to={ownPage ? from! : home} replace />
  }

  const onSubmit = handleSubmit(async ({ phone, password }) => {
    setServerError(null)
    try {
      await login(phone.trim(), password)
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
            <p role="alert" className={alertClass}>
              {serverError}
            </p>
          )}

          <div>
            <label htmlFor="phone" className={labelClass}>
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
            {errors.phone && <p className={fieldErrorClass}>{errors.phone.message}</p>}
          </div>

          <div>
            <label htmlFor="password" className={labelClass}>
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
            {errors.password && <p className={fieldErrorClass}>{errors.password.message}</p>}
          </div>

          <button type="submit" disabled={isSubmitting} className={primaryButtonClass}>
            {isSubmitting ? 'Logging in…' : 'Log in'}
          </button>
        </form>

        <p className="mt-4 text-center text-sm text-slate-500">
          Want to donate blood?{' '}
          <Link to="/signup" className="font-medium text-brand-700 hover:underline">
            Sign up as a donor
          </Link>
        </p>
      </div>
    </main>
  )
}
