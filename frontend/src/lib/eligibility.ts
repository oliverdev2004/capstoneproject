// Donor rules the signup form checks before sending. The API checks them again; these
// only give the user an answer before they submit. Keep in sync with
// backend/app/services/eligibility.py.
export const MIN_AGE_YEARS = 18
export const MAX_AGE_YEARS = 65
export const MIN_WEIGHT_KG = 50
export const MAX_WEIGHT_KG = 300

// Age in completed years on `today`, the same calculation as age_on in the backend.
export function ageOn(dateOfBirth: string, today: Date = new Date()): number {
  const [year, month, day] = dateOfBirth.split('-').map(Number)
  const hadBirthday =
    today.getMonth() + 1 > month || (today.getMonth() + 1 === month && today.getDate() >= day)
  return today.getFullYear() - year - (hadBirthday ? 0 : 1)
}

// Today's date as YYYY-MM-DD in the user's own time zone, the format date inputs use.
export function todayISO(): string {
  const now = new Date()
  const pad = (n: number) => String(n).padStart(2, '0')
  return `${now.getFullYear()}-${pad(now.getMonth() + 1)}-${pad(now.getDate())}`
}
