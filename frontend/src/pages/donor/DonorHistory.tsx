import { errorMessage } from '../../api/client'
import { useMyHistory } from '../../hooks/useDonor'
import { formatDateTime } from '../../lib/dates'
import type { MatchStatus, Urgency } from '../../types'

const STATUS: Record<MatchStatus, { label: string; className: string }> = {
  suggested: { label: 'Suggested', className: 'bg-slate-100 text-slate-700' },
  contacted: { label: 'Contacted', className: 'bg-sky-100 text-sky-800' },
  donated: { label: 'Donated', className: 'bg-emerald-100 text-emerald-800' },
  declined: { label: 'Declined', className: 'bg-slate-200 text-slate-600' },
}

const URGENCY: Record<Urgency, { label: string; className: string }> = {
  critical: { label: 'Critical', className: 'text-brand-700' },
  urgent: { label: 'Urgent', className: 'text-amber-700' },
  routine: { label: 'Routine', className: 'text-slate-600' },
}

// Every time a hospital's matching suggested this donor, newest first.
export function DonorHistory() {
  const history = useMyHistory()

  if (history.isPending) return <p className="text-slate-500">Loading your history…</p>
  if (history.isError) {
    return (
      <p role="alert" className="text-brand-700">
        {errorMessage(history.error, 'Could not load your history')}
      </p>
    )
  }

  const items = history.data
  const donations = items.filter((item) => item.status === 'donated').length

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-baseline justify-between gap-2">
        <h1 className="text-2xl font-semibold">History</h1>
        {items.length > 0 && (
          <p className="text-sm text-slate-500">
            {donations} {donations === 1 ? 'donation' : 'donations'} through this system
          </p>
        )}
      </div>

      {items.length === 0 ? (
        <section className="rounded-lg border border-dashed border-slate-300 bg-white p-8 text-center">
          <p className="font-medium">No requests yet</p>
          <p className="mt-1 text-sm text-slate-500">
            When a hospital near you needs your blood type, it will appear here.
          </p>
        </section>
      ) : (
        <ul className="divide-y divide-slate-200 rounded-lg border border-slate-200 bg-white">
          {items.map((item) => (
            <li
              key={item.match_id}
              className="flex flex-wrap items-center justify-between gap-x-4 gap-y-2 p-4"
            >
              <div>
                <p className="font-medium">{item.hospital_name}</p>
                <p className="text-sm text-slate-500">
                  {formatDateTime(item.suggested_at)} ·{' '}
                  <span className={URGENCY[item.urgency].className}>
                    {URGENCY[item.urgency].label}
                  </span>{' '}
                  · {item.distance_km.toFixed(1)} km away
                </p>
              </div>
              <span
                className={`rounded-full px-2.5 py-0.5 text-sm font-medium ${STATUS[item.status].className}`}
              >
                {STATUS[item.status].label}
              </span>
            </li>
          ))}
        </ul>
      )}
    </div>
  )
}
