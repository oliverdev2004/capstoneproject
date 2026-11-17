import { Controller, useForm } from 'react-hook-form'

import { errorMessage } from '../../api/client'
import { useUpdateMyDonor } from '../../hooks/useDonor'
import { MAX_WEIGHT_KG, MIN_WEIGHT_KG } from '../../lib/eligibility'
import { alertClass, fieldErrorClass, inputClass, labelClass } from '../../lib/formStyles'
import type { DonorOut, DonorUpdate } from '../../types'
import { LocationPicker, type LatLng } from '../LocationPicker'

interface EditForm {
  weight_kg: string
  location: LatLng
}

// Edits the fields a donor may change themselves: weight and location. Name, date of
// birth and blood type are fixed after signup, and the last donation date is recorded
// by the hospital.
export function EditProfileForm({ donor, onDone }: { donor: DonorOut; onDone: () => void }) {
  const update = useUpdateMyDonor()
  const {
    register,
    control,
    handleSubmit,
    formState: { errors },
  } = useForm<EditForm>({
    defaultValues: {
      weight_kg: String(donor.weight_kg),
      location: { latitude: donor.latitude, longitude: donor.longitude },
    },
  })

  const onSubmit = handleSubmit(async (form) => {
    // Send only what changed.
    const changes: DonorUpdate = {}
    const weight = Number(form.weight_kg)
    if (weight !== donor.weight_kg) changes.weight_kg = weight
    if (form.location.latitude !== donor.latitude || form.location.longitude !== donor.longitude) {
      changes.latitude = form.location.latitude
      changes.longitude = form.location.longitude
    }
    if (Object.keys(changes).length === 0) {
      onDone()
      return
    }
    try {
      await update.mutateAsync(changes)
      onDone()
    } catch {
      // Shown below from update.error.
    }
  })

  return (
    <form onSubmit={onSubmit} noValidate className="space-y-4">
      {update.isError && (
        <p role="alert" className={alertClass}>
          {errorMessage(update.error, 'Could not save your changes')}
        </p>
      )}

      <div className="sm:max-w-40">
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
        <span className={labelClass}>Location</span>
        <Controller
          name="location"
          control={control}
          render={({ field }) => <LocationPicker value={field.value} onChange={field.onChange} />}
        />
      </div>

      <div className="flex gap-2">
        <button
          type="submit"
          disabled={update.isPending}
          className="rounded-md bg-brand-600 px-4 py-2 font-medium text-white hover:bg-brand-700 disabled:opacity-60"
        >
          {update.isPending ? 'Saving…' : 'Save changes'}
        </button>
        <button
          type="button"
          onClick={onDone}
          disabled={update.isPending}
          className="rounded-md border border-slate-300 px-4 py-2 font-medium text-slate-700 hover:bg-slate-100"
        >
          Cancel
        </button>
      </div>
    </form>
  )
}
