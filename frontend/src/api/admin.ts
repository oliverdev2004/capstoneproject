// Calls for the super admin: hospitals with their staff logins, and donors. Every
// route requires the super_admin role; anyone else gets 403.
import type {
  AdminDonorContact,
  AdminDonorPage,
  AdminDonorSummary,
  AdminHospitalCreate,
  AdminHospitalOut,
  AdminHospitalUpdate,
  BloodType,
} from '../types'
import { api } from './client'

export async function listHospitals(): Promise<AdminHospitalOut[]> {
  const { data } = await api.get<AdminHospitalOut[]>('/admin/hospitals')
  return data
}

export async function getHospital(hospitalId: string): Promise<AdminHospitalOut> {
  const { data } = await api.get<AdminHospitalOut>(`/admin/hospitals/${hospitalId}`)
  return data
}

// Creates the hospital and its hospital_staff login together. 409 if the phone is taken.
export async function createHospital(hospital: AdminHospitalCreate): Promise<AdminHospitalOut> {
  const { data } = await api.post<AdminHospitalOut>('/admin/hospitals', hospital)
  return data
}

// Name, address and location only; the staff phone and status cannot be changed here.
export async function updateHospital(
  hospitalId: string,
  changes: AdminHospitalUpdate,
): Promise<AdminHospitalOut> {
  const { data } = await api.patch<AdminHospitalOut>(`/admin/hospitals/${hospitalId}`, changes)
  return data
}

// Staff can no longer log in and their current sessions end. 409 if already suspended.
export async function suspendHospital(hospitalId: string): Promise<AdminHospitalOut> {
  const { data } = await api.post<AdminHospitalOut>(`/admin/hospitals/${hospitalId}/suspend`)
  return data
}

// 409 if the hospital is already active.
export async function reactivateHospital(hospitalId: string): Promise<AdminHospitalOut> {
  const { data } = await api.post<AdminHospitalOut>(`/admin/hospitals/${hospitalId}/reactivate`)
  return data
}

// Filters for the donor list. Leave a filter out to not filter on it.
export interface DonorListParams {
  page: number
  pageSize: number
  bloodType?: BloodType
  available?: boolean
  eligible?: boolean
  // Part of the name, any case.
  search?: string
}

// One page of donors, sorted by name, with the total matching the filters. The list
// has no phone numbers; see getDonorContact.
export async function listDonors(params: DonorListParams): Promise<AdminDonorPage> {
  const { data } = await api.get<AdminDonorPage>('/admin/donors', {
    params: {
      page: params.page,
      page_size: params.pageSize,
      blood_type: params.bloodType,
      available: params.available,
      eligible: params.eligible,
      search: params.search || undefined,
    },
  })
  return data
}

// Counts for every donor in the system: total, available, eligible now, per blood type.
export async function getDonorSummary(): Promise<AdminDonorSummary> {
  const { data } = await api.get<AdminDonorSummary>('/admin/donors/summary')
  return data
}

// A donor's phone number, fetched only when the admin asks to see it.
export async function getDonorContact(donorId: string): Promise<AdminDonorContact> {
  const { data } = await api.get<AdminDonorContact>(`/admin/donors/${donorId}/contact`)
  return data
}
