import { formatDate } from '../../lib/dates'
import type { Eligibility, EligibilityStatus } from '../../types'

const STYLE: Record<EligibilityStatus, { box: string; dot: string; title: string }> = {
  eligible: {
    box: 'border-emerald-200 bg-emerald-50',
    dot: 'bg-emerald-500',
    title: 'You can donate',
  },
  temporarily_deferred: {
    box: 'border-amber-200 bg-amber-50',
    dot: 'bg-amber-500',
    title: 'You cannot donate right now',
  },
  not_eligible: {
    box: 'border-slate-300 bg-slate-100',
    dot: 'bg-slate-500',
    title: 'You are not eligible to donate',
  },
}

// The donor's current status, why, and when they can donate next.
export function EligibilityCard({ eligibility }: { eligibility: Eligibility }) {
  const style = STYLE[eligibility.status]

  return (
    <section className={`rounded-lg border p-5 ${style.box}`} aria-labelledby="status-title">
      <div className="flex items-center gap-2">
        <span className={`h-2.5 w-2.5 rounded-full ${style.dot}`} aria-hidden="true" />
        <h2 id="status-title" className="text-lg font-semibold">
          {style.title}
        </h2>
      </div>

      {eligibility.status === 'eligible' && (
        <p className="mt-2 text-slate-700">
          Hospitals near you can contact you when a patient needs your blood type.
        </p>
      )}

      {eligibility.next_eligible_on && (
        <p className="mt-3">
          <span className="block text-sm text-slate-600">Next eligible date</span>
          <span className="text-2xl font-semibold">
            {formatDate(eligibility.next_eligible_on)}
          </span>
        </p>
      )}

      {/* With a next eligible date, the cooldown is the only reason and the date says it. */}
      {!eligibility.next_eligible_on && eligibility.reasons.length > 0 && (
        <ul className="mt-3 list-disc space-y-1 pl-5 text-slate-700">
          {eligibility.reasons.map((reason) => (
            <li key={reason}>{reason}</li>
          ))}
        </ul>
      )}
    </section>
  )
}
