// Option lists and labels for the API's enum values, typed so they stay in sync with the backend.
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
