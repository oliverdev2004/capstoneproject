// Formats a YYYY-MM-DD date from the API as e.g. "15 December 2026".
//
// The parts are read directly instead of using new Date("2026-12-15"), which is parsed
// as midnight UTC and can show the previous day in time zones behind UTC.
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
