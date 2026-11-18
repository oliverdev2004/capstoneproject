// Calls for the super admin: hospitals and their staff logins. Every route requires
// the super_admin role; anyone else gets 403.
import type { AdminHospitalCreate, AdminHospitalOut, AdminHospitalUpdate } from '../types'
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
