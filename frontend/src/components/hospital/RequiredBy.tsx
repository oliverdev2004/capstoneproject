import { formatDate } from '../../lib/dates'
import { todayISO } from '../../lib/eligibility'

// "by 9 November 2026", in red with "overdue" when an open request is past its date.
export function RequiredBy({ date, open }: { date: string; open: boolean }) {
  const overdue = open && date < todayISO()
  return (
    <span className={overdue ? 'font-medium text-brand-700' : 'text-slate-500'}>
      by {formatDate(date)}
      {overdue && ' (overdue)'}
    </span>
  )
}
