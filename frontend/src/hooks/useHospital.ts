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

// Cache keys for the hospital's data; keys sharing a prefix are invalidated together.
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

// One request, taken from the cached list (undefined while loading, null if not found).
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

// The suggested donors of several requests, fetched in parallel.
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

// Changes a match's status, then refreshes all requests and suggestions.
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
