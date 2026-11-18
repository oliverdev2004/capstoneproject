import type { ReactNode } from 'react'

import type { MatchStatus, Urgency } from '../../types'

export type BadgeTone = 'neutral' | 'muted' | 'info' | 'success' | 'warning' | 'danger'

const TONE: Record<BadgeTone, string> = {
  neutral: 'bg-slate-100 text-slate-700',
  muted: 'bg-slate-200 text-slate-600',
  info: 'bg-sky-100 text-sky-800',
  success: 'bg-emerald-100 text-emerald-800',
  warning: 'bg-amber-100 text-amber-800',
  danger: 'bg-brand-100 text-brand-700',
}

export function Badge({ tone = 'neutral', children }: { tone?: BadgeTone; children: ReactNode }) {
  return (
    <span
      className={`inline-flex items-center rounded-full px-2.5 py-0.5 text-sm font-medium whitespace-nowrap ${TONE[tone]}`}
    >
      {children}
    </span>
  )
}

// Same colours as the donor's history page (pages/donor/DonorHistory.tsx).
const MATCH_STATUS: Record<MatchStatus, { label: string; tone: BadgeTone }> = {
  suggested: { label: 'Suggested', tone: 'neutral' },
  contacted: { label: 'Contacted', tone: 'info' },
  donated: { label: 'Donated', tone: 'success' },
  declined: { label: 'Declined', tone: 'muted' },
}

export function StatusBadge({ status }: { status: MatchStatus }) {
  const { label, tone } = MATCH_STATUS[status]
  return <Badge tone={tone}>{label}</Badge>
}

// The donor's history page shows urgency as coloured text (red, amber, slate); these
// are the same colours as badges.
const URGENCY: Record<Urgency, { label: string; tone: BadgeTone }> = {
  critical: { label: 'Critical', tone: 'danger' },
  urgent: { label: 'Urgent', tone: 'warning' },
  routine: { label: 'Routine', tone: 'neutral' },
}

export function UrgencyBadge({ urgency }: { urgency: Urgency }) {
  const { label, tone } = URGENCY[urgency]
  return <Badge tone={tone}>{label}</Badge>
}
