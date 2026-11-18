// Calls for the signed-in hospital: its profile, patients, blood requests, matching
// and the donors suggested for each request. The API limits every call to the caller's
// own hospital.
import type {
  HospitalOut,
  HospitalUpdate,
  MatchingRunIn,
  MatchingRunOut,
  MatchOut,
  MatchStatus,
  PatientIn,
  PatientOut,
  PatientUpdate,
  RequestIn,
  RequestOut,
  RequestSuggestionsOut,
} from '../types'
import { api } from './client'

// --- hospital profile --------------------------------------------------------------

export async function getMyHospital(): Promise<HospitalOut> {
  const { data } = await api.get<HospitalOut>('/hospitals/me')
  return data
}

export async function updateMyHospital(changes: HospitalUpdate): Promise<HospitalOut> {
  const { data } = await api.patch<HospitalOut>('/hospitals/me', changes)
  return data
}

// --- patients ----------------------------------------------------------------------

export async function listPatients(): Promise<PatientOut[]> {
  const { data } = await api.get<PatientOut[]>('/patients')
  return data
}

export async function getPatient(patientId: string): Promise<PatientOut> {
  const { data } = await api.get<PatientOut>(`/patients/${patientId}`)
  return data
}

export async function createPatient(patient: PatientIn): Promise<PatientOut> {
  const { data } = await api.post<PatientOut>('/patients', patient)
  return data
}

export async function updatePatient(patientId: string, changes: PatientUpdate): Promise<PatientOut> {
  const { data } = await api.patch<PatientOut>(`/patients/${patientId}`, changes)
  return data
}

// 409 if the patient has donated matches, or contacted donors on an open request.
export async function deletePatient(patientId: string): Promise<void> {
  await api.delete(`/patients/${patientId}`)
}

// --- blood requests ----------------------------------------------------------------

export async function listRequests(): Promise<RequestOut[]> {
  const { data } = await api.get<RequestOut[]>('/requests')
  return data
}

export async function createRequest(request: RequestIn): Promise<RequestOut> {
  const { data } = await api.post<RequestOut>('/requests', request)
  return data
}

export async function cancelRequest(requestId: string): Promise<RequestOut> {
  const { data } = await api.post<RequestOut>(`/requests/${requestId}/cancel`)
  return data
}

// --- matching ----------------------------------------------------------------------

// With no request ids, matches every open request of the hospital. Replaces the
// previous suggestions of each request it covers.
export async function runMatching(body: MatchingRunIn = {}): Promise<MatchingRunOut> {
  const { data } = await api.post<MatchingRunOut>('/matching/run', body)
  return data
}

// Reads the stored suggestions; it does not run the matcher. Declined donors are left out.
export async function getSuggestions(requestId: string): Promise<RequestSuggestionsOut> {
  const { data } = await api.get<RequestSuggestionsOut>(`/requests/${requestId}/suggestions`)
  return data
}

// Allowed changes: suggested -> contacted, then contacted -> donated or declined.
// Anything else is a 409, as is contacting or donating on a closed request or for a
// donor who is no longer eligible.
export async function updateMatchStatus(matchId: string, status: MatchStatus): Promise<MatchOut> {
  const { data } = await api.patch<MatchOut>(`/matches/${matchId}`, { status })
  return data
}
