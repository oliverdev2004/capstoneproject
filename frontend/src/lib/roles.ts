import type { UserRole } from '../types'

// The page each role lands on after logging in. Each role's pages live under this path.
export const HOME_PATH: Record<UserRole, string> = {
  donor: '/donor',
  hospital_staff: '/hospital',
  super_admin: '/admin',
}

export const ROLE_LABEL: Record<UserRole, string> = {
  donor: 'Donor',
  hospital_staff: 'Hospital staff',
  super_admin: 'Administrator',
}
