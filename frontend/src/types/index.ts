// Friendly names for the API types. api.ts is generated from the backend's OpenAPI
// schema by `npm run gen:types`; never edit it by hand.
import type { components } from './api'

type Schemas = components['schemas']

export type TokenResponse = Schemas['TokenResponse']
export type LoginRequest = Schemas['LoginRequest']

export type DonorOut = Schemas['DonorOut']
export type DonorSignup = Schemas['DonorSignup']
export type DonorUpdate = Schemas['DonorUpdate']
export type Eligibility = Schemas['EligibilityOut']
export type DonorHistoryItem = Schemas['DonorHistoryItemOut']

export type HospitalOut = Schemas['HospitalOut']
export type HospitalUpdate = Schemas['HospitalUpdate']

export type PatientOut = Schemas['PatientOut']
export type PatientIn = Schemas['PatientIn']
export type PatientUpdate = Schemas['PatientUpdate']

export type RequestOut = Schemas['RequestOut']
export type RequestIn = Schemas['RequestIn']

export type MatchingRunIn = Schemas['MatchingRunIn']
export type MatchingRunOut = Schemas['MatchingRunOut']
export type UnmatchedUnitOut = Schemas['UnmatchedUnitOut']
export type RequestSuggestionsOut = Schemas['RequestSuggestionsOut']
export type DonorSuggestionOut = Schemas['DonorSuggestionOut']

export type MatchStatusIn = Schemas['MatchStatusIn']
export type MatchOut = Schemas['MatchOut']

export type AdminHospitalOut = Schemas['AdminHospitalOut']
export type AdminHospitalCreate = Schemas['AdminHospitalCreate']
export type AdminHospitalUpdate = Schemas['AdminHospitalUpdate']
export type HospitalStatus = AdminHospitalOut['status']
export type AdminDonorOut = Schemas['AdminDonorOut']
export type AdminDonorPage = Schemas['AdminDonorPage']
export type AdminDonorSummary = Schemas['AdminDonorSummary']
export type AdminDonorContact = Schemas['AdminDonorContact']

export type BloodType = DonorOut['blood_type']
export type EligibilityStatus = Eligibility['status']
export type MatchStatus = DonorHistoryItem['status']
export type Urgency = DonorHistoryItem['urgency']
export type RequestStatus = RequestOut['status']

// The role travels inside the access token, not in a response body, so it is not in
// the OpenAPI schema. Keep in sync with UserRole in backend/app/core/enums.py.
export type UserRole = 'super_admin' | 'hospital_staff' | 'donor'
