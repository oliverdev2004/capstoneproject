import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'

import { getMyDonor, getMyEligibility, getMyHistory, updateMyDonor } from '../api/donors'

// Cache keys for the donor's own data. AuthProvider clears the whole cache on login
// and logout, so one donor never sees another's cached data.
export const donorKeys = {
  me: ['donor', 'me'] as const,
  eligibility: ['donor', 'me', 'eligibility'] as const,
  history: ['donor', 'me', 'history'] as const,
}

export function useMyDonor() {
  return useQuery({ queryKey: donorKeys.me, queryFn: getMyDonor })
}

export function useMyEligibility() {
  return useQuery({ queryKey: donorKeys.eligibility, queryFn: getMyEligibility })
}

export function useMyHistory() {
  return useQuery({ queryKey: donorKeys.history, queryFn: getMyHistory })
}

// Saves profile changes, then refreshes eligibility, which can depend on them
// (weight, availability).
export function useUpdateMyDonor() {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: updateMyDonor,
    onSuccess: (donor) => {
      queryClient.setQueryData(donorKeys.me, donor)
      return queryClient.invalidateQueries({ queryKey: donorKeys.eligibility })
    },
  })
}
