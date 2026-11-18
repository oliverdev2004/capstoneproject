import { useForm, useWatch } from 'react-hook-form'

import { errorMessage } from '../../api/client'
import { Button, Input, Select } from '../../components/ui'
import { useCreatePatient, useUpdatePatient } from '../../hooks/useHospital'
import { BLOOD_TYPES } from '../../lib/enums'
import { alertClass, fieldErrorClass, inputClass, labelClass } from '../../lib/formStyles'
import type { BloodType, PatientOut, PatientUpdate } from '../../types'

// Limits from PatientIn / PatientUpdate in backend/app/schemas/patient.py.
const NAME_MIN = 2
const NAME_MAX = 200
const NOTES_MAX = 500

interface PatientFormValues {
  full_name: string
  blood_type: BloodType | ''
  notes: string
}

interface PatientFormProps {
  // The patient to edit; leave out to add a new one.
  patient?: PatientOut
  // Called after a successful save and on Cancel.
  onDone: () => void
}

// Adds a patient, or edits one. Shown in a modal on the patients page.
export function PatientForm({ patient, onDone }: PatientFormProps) {
  const create = useCreatePatient()
  const update = useUpdatePatient()
  const mutation = patient ? update : create

  const {
    register,
    control,
    handleSubmit,
    formState: { errors },
  } = useForm<PatientFormValues>({
    defaultValues: {
      full_name: patient?.full_name ?? '',
      blood_type: patient?.blood_type ?? '',
      notes: patient?.notes ?? '',
    },
  })

  const chosenBloodType = useWatch({ control, name: 'blood_type' })
  const bloodTypeChanged = !!patient && chosenBloodType !== patient.blood_type

  const onSubmit = handleSubmit(async (form) => {
    const full_name = form.full_name.trim()
    const blood_type = form.blood_type as BloodType
    // An empty notes box means "no notes", which the API stores as null.
    const notes = form.notes.trim() || null

    try {
      if (!patient) {
        await create.mutateAsync({ full_name, blood_type, notes })
      } else {
        // Send only what changed, like the donor profile form.
        const changes: PatientUpdate = {}
        if (full_name !== patient.full_name) changes.full_name = full_name
        if (blood_type !== patient.blood_type) changes.blood_type = blood_type
        if (notes !== patient.notes) changes.notes = notes
        if (Object.keys(changes).length > 0) {
          await update.mutateAsync({ patientId: patient.id, changes })
        }
      }
      onDone()
    } catch {
      // Shown below from mutation.error.
    }
  })

  return (
    <form onSubmit={onSubmit} noValidate className="space-y-4">
      {mutation.isError && (
        <p role="alert" className={alertClass}>
          {errorMessage(mutation.error, 'Could not save the patient')}
        </p>
      )}

      <Input
        label="Full name"
        required
        autoComplete="off"
        error={errors.full_name?.message}
        {...register('full_name', {
          validate: (v) => {
            const name = v.trim()
            if (name.length < NAME_MIN) return 'Enter the patient’s full name'
            if (name.length > NAME_MAX) return `Use at most ${NAME_MAX} characters`
            return true
          },
        })}
      />

      <Select
        label="Blood type"
        required
        placeholder="Choose…"
        error={errors.blood_type?.message}
        hint={
          bloodTypeChanged
            ? 'Changing the blood type removes the suggested donors on this patient’s open requests.'
            : undefined
        }
        {...register('blood_type', { required: 'Choose the blood type' })}
      >
        {BLOOD_TYPES.map((type) => (
          <option key={type} value={type}>
            {type}
          </option>
        ))}
      </Select>

      <div>
        <label htmlFor="patient-notes" className={labelClass}>
          Notes <span className="font-normal text-slate-500">(optional)</span>
        </label>
        <textarea
          id="patient-notes"
          rows={3}
          aria-invalid={!!errors.notes}
          className={inputClass}
          {...register('notes', {
            validate: (v) => v.trim().length <= NOTES_MAX || `Use at most ${NOTES_MAX} characters`,
          })}
        />
        {errors.notes && <p className={fieldErrorClass}>{errors.notes.message}</p>}
      </div>

      <div className="flex justify-end gap-2">
        <Button variant="secondary" onClick={onDone} disabled={mutation.isPending}>
          Cancel
        </Button>
        <Button type="submit" loading={mutation.isPending}>
          {patient ? 'Save changes' : 'Add patient'}
        </Button>
      </div>
    </form>
  )
}
