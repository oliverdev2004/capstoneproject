import { useForm } from 'react-hook-form'

import { errorMessage } from '../../api/client'
import { useCreateRequest } from '../../hooks/useHospital'
import { todayISO } from '../../lib/eligibility'
import { URGENCIES, URGENCY_LABEL } from '../../lib/enums'
import { alertClass } from '../../lib/formStyles'
import type { PatientOut, Urgency } from '../../types'
import { Button, Input, Select } from '../ui'

// Limits from RequestIn in backend/app/schemas/request.py.
const MIN_UNITS = 1
const MAX_UNITS = 10

interface RequestFormValues {
  urgency: Urgency | ''
  units: string
  required_by: string
}

// Creates a blood request for one patient. The blood type comes from the patient.
export function RequestForm({ patient, onDone }: { patient: PatientOut; onDone: () => void }) {
  const create = useCreateRequest()
  const today = todayISO()
  const {
    register,
    handleSubmit,
    formState: { errors },
  } = useForm<RequestFormValues>({
    defaultValues: { urgency: '', units: '1', required_by: '' },
  })

  const onSubmit = handleSubmit(async (form) => {
    try {
      await create.mutateAsync({
        patient_id: patient.id,
        urgency: form.urgency as Urgency,
        units: Number(form.units),
        required_by: form.required_by || null,
      })
      onDone()
    } catch {
      // Shown below from create.error.
    }
  })

  return (
    <form onSubmit={onSubmit} noValidate className="space-y-4">
      <p className="text-sm text-slate-600">
        For <span className="font-medium text-slate-900">{patient.full_name}</span>, blood type{' '}
        <span className="font-semibold text-brand-700">{patient.blood_type}</span>.
      </p>

      {create.isError && (
        <p role="alert" className={alertClass}>
          {errorMessage(create.error, 'Could not create the request')}
        </p>
      )}

      <div className="grid gap-4 sm:grid-cols-2">
        <Select
          label="Urgency"
          required
          placeholder="Choose…"
          error={errors.urgency?.message}
          {...register('urgency', { required: 'Choose how urgent it is' })}
        >
          {URGENCIES.map((urgency) => (
            <option key={urgency} value={urgency}>
              {URGENCY_LABEL[urgency]}
            </option>
          ))}
        </Select>

        <Input
          label="Units needed"
          required
          type="number"
          inputMode="numeric"
          min={MIN_UNITS}
          max={MAX_UNITS}
          step={1}
          error={errors.units?.message}
          {...register('units', {
            validate: (v) => {
              const units = Number(v)
              if (v.trim() === '' || !Number.isInteger(units)) return 'Enter a whole number of units'
              if (units < MIN_UNITS) return `At least ${MIN_UNITS} unit`
              if (units > MAX_UNITS) return `At most ${MAX_UNITS} units per request`
              return true
            },
          })}
        />
      </div>

      <Input
        label={
          <>
            Needed by <span className="font-normal text-slate-500">(optional)</span>
          </>
        }
        type="date"
        min={today}
        containerClassName="sm:max-w-xs"
        error={errors.required_by?.message}
        {...register('required_by', {
          validate: (v) => !v || v >= today || 'The date cannot be in the past',
        })}
      />

      <div className="flex justify-end gap-2">
        <Button variant="secondary" onClick={onDone} disabled={create.isPending}>
          Cancel
        </Button>
        <Button type="submit" loading={create.isPending}>
          Create request
        </Button>
      </div>
    </form>
  )
}
