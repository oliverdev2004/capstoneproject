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
