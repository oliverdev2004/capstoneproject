import { useMutation, useQueries, useQuery, useQueryClient } from '@tanstack/react-query'

import {
  cancelRequest,
  createPatient,
  createRequest,
  deletePatient,
  getMyHospital,
  getPatient,
  getSuggestions,
  listPatients,
  listRequests,
  runMatching,
  updateMatchStatus,
  updateMyHospital,
  updatePatient,
} from '../api/hospital'
import type { MatchStatus, PatientUpdate, RequestOut } from '../types'

// Cache keys for the hospital's data. Keys that share a prefix can be invalidated
// together: hospitalKeys.allSuggestions covers every request's suggestions.
// AuthProvider clears the whole cache on login and logout, so one hospital never sees
// another's cached data.
export const hospitalKeys = {
  me: ['hospital', 'me'] as const,
  patients: ['hospital', 'patients'] as const,
  patient: (patientId: string) => ['hospital', 'patients', patientId] as const,
  requests: ['hospital', 'requests'] as const,
  allSuggestions: ['hospital', 'suggestions'] as const,
  suggestions: (requestId: string) => ['hospital', 'suggestions', requestId] as const,
}

// --- hospital profile --------------------------------------------------------------

export function useMyHospital() {
  return useQuery({ queryKey: hospitalKeys.me, queryFn: getMyHospital })
}

export function useUpdateMyHospital() {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: updateMyHospital,
    onSuccess: (hospital) => {
      queryClient.setQueryData(hospitalKeys.me, hospital)
    },
  })
}

// --- patients ----------------------------------------------------------------------

export function usePatients() {
  return useQuery({ queryKey: hospitalKeys.patients, queryFn: listPatients })
}

export function usePatient(patientId: string) {
  return useQuery({
    queryKey: hospitalKeys.patient(patientId),
    queryFn: () => getPatient(patientId),
  })
}

export function useCreatePatient() {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: createPatient,
    onSuccess: () => queryClient.invalidateQueries({ queryKey: hospitalKeys.patients }),
  })
}

// Suggestions show the patient's blood type, so they are refreshed too.
export function useUpdatePatient() {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: ({ patientId, changes }: { patientId: string; changes: PatientUpdate }) =>
      updatePatient(patientId, changes),
    onSuccess: (patient) => {
      queryClient.setQueryData(hospitalKeys.patient(patient.id), patient)
      return Promise.all([
        queryClient.invalidateQueries({ queryKey: hospitalKeys.patients, exact: true }),
        queryClient.invalidateQueries({ queryKey: hospitalKeys.allSuggestions }),
      ])
    },
  })
}

// Deleting a patient also deletes their requests and those requests' matches.
export function useDeletePatient() {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: deletePatient,
    onSuccess: (_data, patientId) => {
      queryClient.removeQueries({ queryKey: hospitalKeys.patient(patientId) })
      return Promise.all([
        queryClient.invalidateQueries({ queryKey: hospitalKeys.patients }),
        queryClient.invalidateQueries({ queryKey: hospitalKeys.requests }),
        queryClient.invalidateQueries({ queryKey: hospitalKeys.allSuggestions }),
      ])
    },
  })
}

// --- blood requests ----------------------------------------------------------------

export function useRequests() {
  return useQuery({ queryKey: hospitalKeys.requests, queryFn: listRequests })
}

// One request, found in the list: the API has no GET /requests/{id}. Shares the list's
// cache, so it costs no extra call. `data` is undefined while loading and null when the
// hospital has no request with this id.
export function useRequest(requestId: string) {
  return useQuery({
    queryKey: hospitalKeys.requests,
    queryFn: listRequests,
    select: (requests: RequestOut[]) => requests.find((r) => r.id === requestId) ?? null,
  })
}

export function useCreateRequest() {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: createRequest,
    onSuccess: () => queryClient.invalidateQueries({ queryKey: hospitalKeys.requests }),
  })
}

export function useCancelRequest() {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: cancelRequest,
    onSuccess: (request) =>
      Promise.all([
        queryClient.invalidateQueries({ queryKey: hospitalKeys.requests }),
        queryClient.invalidateQueries({ queryKey: hospitalKeys.suggestions(request.id) }),
      ]),
  })
}

// --- matching ----------------------------------------------------------------------

export function useSuggestions(requestId: string) {
  return useQuery({
    queryKey: hospitalKeys.suggestions(requestId),
    queryFn: () => getSuggestions(requestId),
  })
}

// The donors of several requests at once: one call per request, run in parallel. Uses
// the same cache entries as useSuggestions, so a request page opened afterwards shows
// its donors at once, and the mutations' invalidation refreshes these too.
export function useSuggestionsFor(requestIds: string[]) {
  return useQueries({
    queries: requestIds.map((requestId) => ({
      queryKey: hospitalKeys.suggestions(requestId),
      queryFn: () => getSuggestions(requestId),
    })),
  })
}

// A run replaces the suggestions of every request it covers.
export function useRunMatching() {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: runMatching,
    onSuccess: () =>
      Promise.all([
        queryClient.invalidateQueries({ queryKey: hospitalKeys.requests }),
        queryClient.invalidateQueries({ queryKey: hospitalKeys.allSuggestions }),
      ]),
  })
}

// Marking a donation can fulfil the request, and it removes that donor's suggestions on
// every other request, so all requests' suggestions are refreshed, not only this one's.
// Refreshed after a failure too: a 409 usually means someone else changed the request
// or donor meanwhile, so the page is out of date.
export function useUpdateMatchStatus() {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: ({ matchId, status }: { matchId: string; status: MatchStatus }) =>
      updateMatchStatus(matchId, status),
    onSettled: () =>
      Promise.all([
        queryClient.invalidateQueries({ queryKey: hospitalKeys.requests }),
        queryClient.invalidateQueries({ queryKey: hospitalKeys.allSuggestions }),
      ]),
  })
}
