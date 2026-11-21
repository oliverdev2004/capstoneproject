import {
  keepPreviousData,
  useMutation,
  useQuery,
  useQueryClient,
  type QueryClient,
} from '@tanstack/react-query'

import {
  createHospital,
  getDonorContact,
  getDonorSummary,
  getHospital,
  listDonors,
  listHospitals,
  reactivateHospital,
  suspendHospital,
  updateHospital,
  type DonorListParams,
} from '../api/admin'
import type { AdminHospitalOut, AdminHospitalUpdate } from '../types'

// Cache keys for the admin's data. AuthProvider clears the whole cache on login and
// logout, so another account never sees it.
export const adminKeys = {
  hospitals: ['admin', 'hospitals'] as const,
  hospital: (hospitalId: string) => ['admin', 'hospitals', hospitalId] as const,
  donors: (params: DonorListParams) => ['admin', 'donors', 'list', params] as const,
  donorSummary: ['admin', 'donors', 'summary'] as const,
  donorContact: (donorId: string) => ['admin', 'donors', 'contact', donorId] as const,
}

export function useAdminHospitals() {
  return useQuery({ queryKey: adminKeys.hospitals, queryFn: listHospitals })
}

export function useAdminHospital(hospitalId: string) {
  return useQuery({
    queryKey: adminKeys.hospital(hospitalId),
    queryFn: () => getHospital(hospitalId),
  })
}

// Store the hospital the API returned and refresh the list around it.
function saved(queryClient: QueryClient, hospital: AdminHospitalOut) {
  queryClient.setQueryData(adminKeys.hospital(hospital.id), hospital)
  return queryClient.invalidateQueries({ queryKey: adminKeys.hospitals, exact: true })
}

export function useCreateHospital() {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: createHospital,
    onSuccess: (hospital) => saved(queryClient, hospital),
  })
}

export function useUpdateHospital() {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: ({ hospitalId, changes }: { hospitalId: string; changes: AdminHospitalUpdate }) =>
      updateHospital(hospitalId, changes),
    onSuccess: (hospital) => saved(queryClient, hospital),
  })
}

// Suspend and reactivate refresh the list after a failure too: a 409 means the status
// shown was out of date.
export function useSuspendHospital() {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: suspendHospital,
    onSuccess: (hospital) => saved(queryClient, hospital),
    onError: () => queryClient.invalidateQueries({ queryKey: adminKeys.hospitals }),
  })
}

export function useReactivateHospital() {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: reactivateHospital,
    onSuccess: (hospital) => saved(queryClient, hospital),
    onError: () => queryClient.invalidateQueries({ queryKey: adminKeys.hospitals }),
  })
}

// Keeps showing the previous page while the next one loads, so the table does not
// flash empty when paging or filtering.
export function useAdminDonors(params: DonorListParams) {
  return useQuery({
    queryKey: adminKeys.donors(params),
    queryFn: () => listDonors(params),
    placeholderData: keepPreviousData,
  })
}

export function useAdminDonorSummary() {
  return useQuery({ queryKey: adminKeys.donorSummary, queryFn: getDonorSummary })
}

// Only fetches once `enabled` is true, i.e. after the admin clicks "Show phone".
export function useAdminDonorContact(donorId: string, enabled: boolean) {
  return useQuery({
    queryKey: adminKeys.donorContact(donorId),
    queryFn: () => getDonorContact(donorId),
    enabled,
  })
}
