import { isAxiosError } from 'axios'
import { useEffect, useState } from 'react'
import { Controller, useForm, type UseFormSetError } from 'react-hook-form'

import { errorMessage } from '../../api/client'
import { LocationPicker, type LatLng } from '../../components/LocationPicker'
import { Button, Input } from '../../components/ui'
import { useCreateHospital, useUpdateHospital } from '../../hooks/useAdmin'
import { alertClass, fieldErrorClass, labelClass } from '../../lib/formStyles'
import type { AdminHospitalOut, AdminHospitalUpdate } from '../../types'

// Limits from AdminHospitalCreate / AdminHospitalUpdate in backend/app/schemas/admin.py.
const NAME_MIN = 2
const NAME_MAX = 200
const ADDRESS_MIN = 5
const ADDRESS_MAX = 300
const PASSWORD_MIN = 8
const PASSWORD_MAX = 128

interface HospitalFormValues {
  name: string
  address: string
  location: LatLng | null
  // Create only.
  staff_phone: string
  password: string
  confirm_password: string
}

interface HospitalFormProps {
  // The hospital to edit; leave out to create a new one with its staff login.
  hospital?: AdminHospitalOut
  // Called on Cancel and after a successful save.
  onDone: () => void
  // Called after a hospital is created, so the page can show its login.
  onCreated?: (hospital: AdminHospitalOut) => void
}

// Creates a hospital and its staff login, or edits a hospital's name, address and
// location. Shown in a modal on the Hospitals page.
export function HospitalForm({ hospital, onDone, onCreated }: HospitalFormProps) {
  const create = useCreateHospital()
  const update = useUpdateHospital()
  const saving = create.isPending || update.isPending
  const [serverError, setServerError] = useState<string | null>(null)
  const mapReady = useMountedAfterFrame()

  const {
    register,
    control,
    handleSubmit,
    getValues,
    setError,
    formState: { errors },
  } = useForm<HospitalFormValues>({
    defaultValues: {
      name: hospital?.name ?? '',
      address: hospital?.address ?? '',
      location: hospital ? { latitude: hospital.latitude, longitude: hospital.longitude } : null,
      staff_phone: '',
      password: '',
      confirm_password: '',
    },
  })

  const onSubmit = handleSubmit(async (form) => {
    setServerError(null)
    const name = form.name.trim()
    const address = form.address.trim()
    const location = form.location as LatLng

    try {
      if (!hospital) {
        const created = await create.mutateAsync({
          name,
          address,
          latitude: location.latitude,
          longitude: location.longitude,
          staff_phone: form.staff_phone.trim(),
          password: form.password,
        })
        onCreated?.(created)
      } else {
        // Send only what changed.
        const changes: AdminHospitalUpdate = {}
        if (name !== hospital.name) changes.name = name
        if (address !== hospital.address) changes.address = address
        if (location.latitude !== hospital.latitude || location.longitude !== hospital.longitude) {
          changes.latitude = location.latitude
          changes.longitude = location.longitude
        }
        if (Object.keys(changes).length > 0) {
          await update.mutateAsync({ hospitalId: hospital.id, changes })
        }
      }
      onDone()
    } catch (error) {
      if (!showOnFields(error, setError)) {
        setServerError(errorMessage(error, 'Could not save the hospital'))
      }
    }
  })

  return (
    <form onSubmit={onSubmit} noValidate className="space-y-4">
      {serverError && (
        <p role="alert" className={alertClass}>
          {serverError}
        </p>
      )}

      <Input
        label="Hospital name"
        required
        autoComplete="off"
        error={errors.name?.message}
        {...register('name', {
          validate: (v) => {
            const name = v.trim()
            if (name.length < NAME_MIN) return 'Enter the hospital’s name'
            if (name.length > NAME_MAX) return `Use at most ${NAME_MAX} characters`
            return true
          },
        })}
      />

      <Input
        label="Address"
        required
        autoComplete="off"
        error={errors.address?.message}
        {...register('address', {
          validate: (v) => {
            const address = v.trim()
            if (address.length < ADDRESS_MIN) return `Enter the address (at least ${ADDRESS_MIN} characters)`
            if (address.length > ADDRESS_MAX) return `Use at most ${ADDRESS_MAX} characters`
            return true
          },
        })}
      />

      <div>
        <span className={labelClass}>
          Location<span className="ml-0.5 text-brand-700" aria-hidden="true">*</span>
        </span>
        <p className="mb-2 text-sm text-slate-500">
          Donors are matched by distance from this point, so place it on the hospital.
        </p>
        {mapReady ? (
          <Controller
            name="location"
            control={control}
            rules={{ validate: (v) => v !== null || 'Choose the hospital’s location on the map' }}
            render={({ field }) => (
              <LocationPicker value={field.value} onChange={field.onChange} invalid={!!errors.location} />
            )}
          />
        ) : (
          <div className="h-72 rounded-md border border-slate-300 bg-slate-100" />
        )}
        {errors.location && <p className={fieldErrorClass}>{errors.location.message}</p>}
      </div>

      {!hospital && (
        <fieldset className="space-y-4 border-t border-slate-200 pt-4">
          <legend className="sr-only">Staff login</legend>
          <p className="text-sm text-slate-600">
            The hospital’s staff log in with this phone number and password. Share them with the
            hospital; the phone number cannot be changed later.
          </p>
          <Input
            label="Staff phone"
            required
            type="tel"
            inputMode="numeric"
            autoComplete="off"
            placeholder="8 digits"
            error={errors.staff_phone?.message}
            {...register('staff_phone', {
              required: 'Enter the staff login phone number',
              pattern: { value: /^\s*\d{8}\s*$/, message: 'Phone numbers have 8 digits' },
            })}
          />
          <div className="grid gap-4 sm:grid-cols-2">
            <Input
              label="Initial password"
              required
              type="password"
              autoComplete="new-password"
              error={errors.password?.message}
              {...register('password', {
                required: 'Choose a password',
                minLength: { value: PASSWORD_MIN, message: `Use at least ${PASSWORD_MIN} characters` },
                maxLength: { value: PASSWORD_MAX, message: `Use at most ${PASSWORD_MAX} characters` },
              })}
            />
            <Input
              label="Confirm password"
              required
              type="password"
              autoComplete="new-password"
              error={errors.confirm_password?.message}
              {...register('confirm_password', {
                validate: (v) => v === getValues('password') || 'The passwords do not match',
              })}
            />
          </div>
        </fieldset>
      )}

      <div className="flex justify-end gap-2">
        <Button variant="secondary" onClick={onDone} disabled={saving}>
          Cancel
        </Button>
        <Button type="submit" loading={saving}>
          {hospital ? 'Save changes' : 'Create hospital'}
        </Button>
      </div>
    </form>
  )
}

// Leaflet measures its container once, when the map is created. The modal's content is
// rendered just before the dialog opens, when the container still has no size, which
// leaves the map grey; so the map is created one frame later, once the dialog is open.
function useMountedAfterFrame(): boolean {
  const [ready, setReady] = useState(false)
  useEffect(() => {
    const frame = requestAnimationFrame(() => setReady(true))
    return () => cancelAnimationFrame(frame)
  }, [])
  return ready
}

// Puts the API's error next to the field it is about: a taken phone (409), or 422
// validation messages for known fields. Returns false unless every message was placed,
// so the caller also shows the full message above the form.
function showOnFields(error: unknown, setError: UseFormSetError<HospitalFormValues>): boolean {
  if (!isAxiosError(error)) return false
  const status = error.response?.status
  const detail = (error.response?.data as { detail?: unknown } | undefined)?.detail

  if (status === 409 && typeof detail === 'string') {
    setError('staff_phone', { type: 'server', message: detail })
    return true
  }
  if (status !== 422 || !Array.isArray(detail)) return false

  const field: Record<string, keyof HospitalFormValues> = {
    name: 'name',
    address: 'address',
    latitude: 'location',
    longitude: 'location',
    staff_phone: 'staff_phone',
    password: 'password',
  }
  let allPlaced = detail.length > 0
  for (const item of detail as { loc?: unknown[]; msg?: string }[]) {
    const target = item.loc?.[0] === 'body' ? field[String(item.loc[1])] : undefined
    if (target && item.msg) {
      setError(target, { type: 'server', message: item.msg })
    } else {
      allPlaced = false
    }
  }
  return allPlaced
}
