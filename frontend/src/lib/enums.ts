// Option lists and labels for the API's enum values.
//
// TypeScript types do not exist at runtime, so a list of values has to be written out.
// Each list is built from a Record keyed by the generated union type: if the backend
// adds, removes or renames a value and the types are regenerated, TypeScript reports
// an error here until the list matches.
import type { BloodType, RequestStatus, Urgency } from '../types'

const BLOOD_TYPE_KEYS: Record<BloodType, true> = {
  'O-': true,
  'O+': true,
  'A-': true,
  'A+': true,
  'B-': true,
  'B+': true,
  'AB-': true,
  'AB+': true,
}
export const BLOOD_TYPES = Object.keys(BLOOD_TYPE_KEYS) as BloodType[]

export const URGENCY_LABEL: Record<Urgency, string> = {
  critical: 'Critical',
  urgent: 'Urgent',
  routine: 'Routine',
}
export const URGENCIES = Object.keys(URGENCY_LABEL) as Urgency[]

export const REQUEST_STATUS_LABEL: Record<RequestStatus, string> = {
  open: 'Open',
  fulfilled: 'Fulfilled',
  cancelled: 'Cancelled',
}
