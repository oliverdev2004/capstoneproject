import { useState } from 'react'
import { Controller, useForm } from 'react-hook-form'
import { Link, Navigate, useNavigate } from 'react-router-dom'

import { api, errorMessage } from '../../api/client'
import { DropIcon } from '../../components/layout/DropIcon'
import { LocationPicker, type LatLng } from '../../components/LocationPicker'
import { useAuth } from '../../hooks/useAuth'
import {
  MAX_AGE_YEARS,
  MAX_WEIGHT_KG,
  MIN_AGE_YEARS,
  MIN_WEIGHT_KG,
  ageOn,
  todayISO,
} from '../../lib/eligibility'
import {
  alertClass,
  fieldErrorClass,
  inputClass,
  labelClass,
  primaryButtonClass,
} from '../../lib/formStyles'
import { HOME_PATH } from '../../lib/roles'
import type { BloodType, DonorOut, DonorSignup as DonorSignupBody } from '../../types'

const BLOOD_TYPES: BloodType[] = ['O-', 'O+', 'A-', 'A+', 'B-', 'B+', 'AB-', 'AB+']

interface SignupForm {
  full_name: string
  phone: string
  password: string
  confirm_password: string
  date_of_birth: string
  weight_kg: string
  blood_type: BloodType | ''
  location: LatLng | null
  last_donated_on: string
}

export function DonorSignup() {
  const { user, login } = useAuth()
  const navigate = useNavigate()
  const [serverError, setServerError] = useState<string | null>(null)
  const {
    register,
    control,
    handleSubmit,
    getValues,
    formState: { errors, isSubmitting },
  } = useForm<SignupForm>({
    defaultValues: {
      full_name: '',
      phone: '',
      password: '',
      confirm_password: '',
      date_of_birth: '',
      weight_kg: '',
      blood_type: '',
      location: null,
      last_donated_on: '',
    },
  })

  if (user) return <Navigate to={HOME_PATH[user.role]} replace />

  const today = todayISO()

  const onSubmit = handleSubmit(async (form) => {
    setServerError(null)
    const body: DonorSignupBody = {
      full_name: form.full_name.trim(),
      phone: form.phone.trim(),
      password: form.password,
      date_of_birth: form.date_of_birth,
      weight_kg: Number(form.weight_kg),
      blood_type: form.blood_type as BloodType,
      latitude: form.location!.latitude,
      longitude: form.location!.longitude,
      last_donated_on: form.last_donated_on || null,
    }

    try {
      await api.post<DonorOut>('/donors', body)
    } catch (error) {
      setServerError(errorMessage(error, 'Could not create your account'))
      return
    }

    // The account exists now, so log straight in rather than asking for the details again.
    try {
      await login(body.phone, body.password)
      navigate(HOME_PATH.donor, { replace: true })
    } catch {
      navigate('/login', { replace: true })
    }
  })

  return (
    <main className="px-4 py-10">
      <div className="mx-auto w-full max-w-xl">
        <div className="mb-6 flex flex-col items-center gap-2 text-center">
          <span className="rounded-full bg-brand-100 p-3 text-brand-700">
            <DropIcon className="h-7 w-7" />
          </span>
          <h1 className="text-2xl font-semibold">Become a donor</h1>
          <p className="text-sm text-slate-500">
            Hospitals near you can contact you when a patient needs your blood type.
          </p>
        </div>

        <form
          onSubmit={onSubmit}
          noValidate
          className="space-y-5 rounded-lg border border-slate-200 bg-white p-6 shadow-sm"
        >
          {serverError && (
            <p role="alert" className={alertClass}>
              {serverError}
            </p>
          )}

          <fieldset className="space-y-4">
            <legend className="mb-2 font-semibold">Your account</legend>

            <div>
              <label htmlFor="full_name" className={labelClass}>
                Full name
              </label>
              <input
                id="full_name"
                autoComplete="name"
                aria-invalid={!!errors.full_name}
                className={inputClass}
                {...register('full_name', {
                  validate: (v) => v.trim().length >= 2 || 'Enter your full name',
                  maxLength: { value: 200, message: 'Use at most 200 characters' },
                })}
              />
              {errors.full_name && <p className={fieldErrorClass}>{errors.full_name.message}</p>}
            </div>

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

            <div className="grid gap-4 sm:grid-cols-2">
              <div>
                <label htmlFor="password" className={labelClass}>
                  Password
                </label>
                <input
                  id="password"
                  type="password"
                  autoComplete="new-password"
                  aria-invalid={!!errors.password}
                  className={inputClass}
                  {...register('password', {
                    required: 'Choose a password',
                    minLength: { value: 8, message: 'Use at least 8 characters' },
                    maxLength: { value: 128, message: 'Use at most 128 characters' },
                  })}
                />
                {errors.password && <p className={fieldErrorClass}>{errors.password.message}</p>}
              </div>
              <div>
                <label htmlFor="confirm_password" className={labelClass}>
                  Confirm password
                </label>
                <input
                  id="confirm_password"
                  type="password"
                  autoComplete="new-password"
                  aria-invalid={!!errors.confirm_password}
                  className={inputClass}
                  {...register('confirm_password', {
                    validate: (v) => v === getValues('password') || 'The passwords do not match',
                  })}
                />
                {errors.confirm_password && (
                  <p className={fieldErrorClass}>{errors.confirm_password.message}</p>
                )}
              </div>
            </div>
          </fieldset>

          <fieldset className="space-y-4">
            <legend className="mb-2 font-semibold">About you</legend>

            <div className="grid gap-4 sm:grid-cols-3">
              <div>
                <label htmlFor="date_of_birth" className={labelClass}>
                  Date of birth
                </label>
                <input
                  id="date_of_birth"
                  type="date"
                  max={today}
                  aria-invalid={!!errors.date_of_birth}
                  className={inputClass}
                  {...register('date_of_birth', {
                    required: 'Enter your date of birth',
                    validate: (v) => {
                      const age = ageOn(v)
                      return (
                        (age >= MIN_AGE_YEARS && age <= MAX_AGE_YEARS) ||
                        `Donors must be ${MIN_AGE_YEARS} to ${MAX_AGE_YEARS} years old`
                      )
                    },
                  })}
                />
                {errors.date_of_birth && (
                  <p className={fieldErrorClass}>{errors.date_of_birth.message}</p>
                )}
              </div>

              <div>
                <label htmlFor="weight_kg" className={labelClass}>
                  Weight (kg)
                </label>
                <input
                  id="weight_kg"
                  type="number"
                  inputMode="numeric"
                  min={MIN_WEIGHT_KG}
                  max={MAX_WEIGHT_KG}
                  step={1}
                  aria-invalid={!!errors.weight_kg}
                  className={inputClass}
                  {...register('weight_kg', {
                    required: 'Enter your weight',
                    validate: (v) => {
                      const kg = Number(v)
                      if (!Number.isInteger(kg)) return 'Use whole kilograms'
                      if (kg < MIN_WEIGHT_KG) return `Donors must weigh at least ${MIN_WEIGHT_KG} kg`
                      if (kg > MAX_WEIGHT_KG) return `Enter at most ${MAX_WEIGHT_KG} kg`
                      return true
                    },
                  })}
                />
                {errors.weight_kg && <p className={fieldErrorClass}>{errors.weight_kg.message}</p>}
              </div>

              <div>
                <label htmlFor="blood_type" className={labelClass}>
                  Blood type
                </label>
                <select
                  id="blood_type"
                  aria-invalid={!!errors.blood_type}
                  className={inputClass}
                  {...register('blood_type', { required: 'Choose your blood type' })}
                >
                  <option value="">Choose…</option>
                  {BLOOD_TYPES.map((type) => (
                    <option key={type} value={type}>
                      {type}
                    </option>
                  ))}
                </select>
                {errors.blood_type && (
                  <p className={fieldErrorClass}>{errors.blood_type.message}</p>
                )}
              </div>
            </div>

            <div>
              <label htmlFor="last_donated_on" className={labelClass}>
                Last donation <span className="font-normal text-slate-500">(optional)</span>
              </label>
              <input
                id="last_donated_on"
                type="date"
                max={today}
                aria-invalid={!!errors.last_donated_on}
                className={`${inputClass} sm:max-w-xs`}
                {...register('last_donated_on', {
                  validate: (v) => !v || v <= today || 'This date cannot be in the future',
                })}
              />
              <p className="mt-1 text-sm text-slate-500">
                Leave empty if you have never donated. Donors wait 56 days between donations.
              </p>
              {errors.last_donated_on && (
                <p className={fieldErrorClass}>{errors.last_donated_on.message}</p>
              )}
            </div>
          </fieldset>

          <fieldset>
            <legend className="mb-1 font-semibold">Your location</legend>
            <p className="mb-3 text-sm text-slate-500">
              Used to find hospitals near you. Hospitals see only how far away you are.
            </p>
            <Controller
              name="location"
              control={control}
              rules={{ validate: (v) => v !== null || 'Choose your location on the map' }}
              render={({ field }) => (
                <LocationPicker
                  value={field.value}
                  onChange={field.onChange}
                  invalid={!!errors.location}
                />
              )}
            />
            {errors.location && <p className={fieldErrorClass}>{errors.location.message}</p>}
          </fieldset>

          <button type="submit" disabled={isSubmitting} className={primaryButtonClass}>
            {isSubmitting ? 'Creating your account…' : 'Create donor account'}
          </button>

          <p className="text-center text-sm text-slate-500">
            Already registered?{' '}
            <Link to="/login" className="font-medium text-brand-700 hover:underline">
              Log in
            </Link>
          </p>
        </form>
      </div>
    </main>
  )
}
