// Calls for the signed-in donor's own data.
import type { DonorOut, DonorUpdate, Eligibility } from '../types'
import { api } from './client'

export async function getMyDonor(): Promise<DonorOut> {
  const { data } = await api.get<DonorOut>('/donors/me')
  return data
}

export async function getMyEligibility(): Promise<Eligibility> {
  const { data } = await api.get<Eligibility>('/donors/me/eligibility')
  return data
}

export async function updateMyDonor(changes: DonorUpdate): Promise<DonorOut> {
  const { data } = await api.patch<DonorOut>('/donors/me', changes)
  return data
}
