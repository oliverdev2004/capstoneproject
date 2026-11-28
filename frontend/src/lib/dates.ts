// Formats a YYYY-MM-DD date as e.g. "15 December 2026", without time zone shifts.
export function formatDate(isoDate: string): string {
  const [year, month, day] = isoDate.split('-').map(Number)
  return new Date(year, month - 1, day).toLocaleDateString('en-GB', {
    day: 'numeric',
    month: 'long',
    year: 'numeric',
  })
}

// Formats a timestamp from the API (e.g. "2026-11-17T20:59:12Z") as "17 November 2026"
// in the user's own time zone.
export function formatDateTime(isoDateTime: string): string {
  return new Date(isoDateTime).toLocaleDateString('en-GB', {
    day: 'numeric',
    month: 'long',
    year: 'numeric',
  })
}
