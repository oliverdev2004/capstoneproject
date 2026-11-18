import type { UseQueryResult } from '@tanstack/react-query'
import { useMemo, type ReactNode } from 'react'
import { Link, useNavigate } from 'react-router-dom'

import { errorMessage } from '../../api/client'
import { RequiredBy } from '../../components/hospital/RequiredBy'
import { Button, Table, UrgencyBadge, type Column } from '../../components/ui'
import {
  useMyHospital,
  usePatients,
  useRequests,
  useSuggestionsFor,
} from '../../hooks/useHospital'
import { todayISO } from '../../lib/eligibility'
import { URGENCIES, URGENCY_LABEL } from '../../lib/enums'
import type { PatientOut, RequestOut, RequestSuggestionsOut, Urgency } from '../../types'

const URGENCY_RANK: Record<Urgency, number> = { critical: 0, urgent: 1, routine: 2 }

// Most urgent first; within an urgency, the earliest needed-by date first (so overdue
// requests come first) and requests without a date last; then the oldest first.
function compareOpenRequests(a: RequestOut, b: RequestOut): number {
  return (
    URGENCY_RANK[a.urgency] - URGENCY_RANK[b.urgency] ||
    (a.required_by ?? '9999-12-31').localeCompare(b.required_by ?? '9999-12-31') ||
    a.created_at.localeCompare(b.created_at)
  )
}

// The hospital's overview: counts at the top, then every open request with how many of
// its units already have a donor who was contacted or has donated.
//
// There is no summary endpoint, so the counts come from GET /requests and GET /patients,
// and each open request's progress from its own GET /requests/{id}/suggestions.
export function Dashboard() {
  const navigate = useNavigate()
  const hospital = useMyHospital()
  const requests = useRequests()
  const patients = usePatients()

  const today = todayISO()
  const all = useMemo(() => requests.data ?? [], [requests.data])
  const open = useMemo(() => all.filter((r) => r.status === 'open').sort(compareOpenRequests), [all])
  const progress = useSuggestionsFor(open.map((r) => r.id))
  const progressById = new Map(open.map((r, i) => [r.id, progress[i]]))
  const patientsById = new Map((patients.data ?? []).map((p) => [p.id, p]))

  const loading = requests.isPending || patients.isPending
  const loadError = requests.error ?? patients.error
  const count = (n: number) => (loading ? '…' : String(n))
  const openByUrgency = (u: Urgency) => open.filter((r) => r.urgency === u).length
  const overdue = open.filter((r) => r.required_by !== null && r.required_by < today).length

  const columns: Column<RequestOut>[] = [
    {
      key: 'patient',
      header: 'Patient',
      cell: (r) => (
        <span className="font-medium text-slate-900">
          {patientsById.get(r.patient_id)?.full_name ?? 'Unknown patient'}
        </span>
      ),
    },
    {
      key: 'blood',
      header: 'Blood type',
      className: 'whitespace-nowrap',
      cell: (r) => <BloodType patient={patientsById.get(r.patient_id)} />,
    },
    { key: 'urgency', header: 'Urgency', cell: (r) => <UrgencyBadge urgency={r.urgency} /> },
    { key: 'units', header: 'Units', className: 'tabular-nums', cell: (r) => r.units },
    {
      key: 'needed',
      header: 'Needed by',
      className: 'whitespace-nowrap',
      cell: (r) =>
        r.required_by ? <RequiredBy date={r.required_by} open /> : <span className="text-slate-400">—</span>,
    },
    {
      key: 'progress',
      header: 'Donors',
      className: 'whitespace-nowrap',
      cell: (r) => <Progress request={r} query={progressById.get(r.id)} />,
    },
    {
      key: 'link',
      header: <span className="sr-only">Details</span>,
      cell: (r) => (
        <Link
          to={`/hospital/requests/${r.id}`}
          className="font-medium whitespace-nowrap text-brand-700 hover:underline"
        >
          View donors
        </Link>
      ),
    },
  ]

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <p className="text-sm text-slate-500">Dashboard</p>
          <h1 className="text-2xl font-semibold">
            {hospital.data?.name ?? (hospital.isPending ? 'Loading…' : 'Your hospital')}
          </h1>
          {hospital.data && <p className="text-sm text-slate-500">{hospital.data.address}</p>}
        </div>
        <div className="flex gap-2">
          <Button variant="secondary" onClick={() => navigate('/hospital/patients', { state: { addPatient: true } })}>
            Add patient
          </Button>
          <Button onClick={() => navigate('/hospital/matching')}>Run matching</Button>
        </div>
      </div>

      {loadError ? (
        <div className="space-y-3 rounded-lg border border-brand-100 bg-brand-50 p-5">
          <p role="alert" className="text-brand-700">
            {errorMessage(loadError, 'Could not load the dashboard')}
          </p>
          <Button
            variant="secondary"
            onClick={() => {
              void requests.refetch()
              void patients.refetch()
            }}
          >
            Try again
          </Button>
        </div>
      ) : (
        <>
          <section aria-label="Summary" className="grid grid-cols-2 gap-3 sm:grid-cols-4">
            <StatCard label="Open requests" value={count(open.length)} to="/hospital/matching" emphasis />
            {URGENCIES.map((u) => (
              <StatCard
                key={u}
                label={`${URGENCY_LABEL[u]} open`}
                value={count(openByUrgency(u))}
                href="#open-requests"
                tone={u === 'critical' && openByUrgency(u) > 0 ? 'danger' : undefined}
              />
            ))}
            <StatCard
              label="Overdue open"
              value={count(overdue)}
              href="#open-requests"
              tone={overdue > 0 ? 'danger' : undefined}
            />
            <StatCard
              label="Fulfilled"
              value={count(all.filter((r) => r.status === 'fulfilled').length)}
              to="/hospital/patients"
            />
            <StatCard
              label="Cancelled"
              value={count(all.filter((r) => r.status === 'cancelled').length)}
              to="/hospital/patients"
            />
            <StatCard label="Patients" value={count(patients.data?.length ?? 0)} to="/hospital/patients" />
          </section>

          <section id="open-requests" className="scroll-mt-4 space-y-3">
            <div>
              <h2 className="text-lg font-semibold">Open requests by urgency</h2>
              <p className="text-sm text-slate-500">
                Critical first, then urgent, then routine; within each, the earliest needed-by
                date first. A unit is covered once its donor has been contacted or has donated.
              </p>
            </div>
            {!loading && open.length === 0 ? (
              <div className="rounded-lg border border-dashed border-slate-300 bg-white p-8 text-center">
                <p className="font-medium">No open requests</p>
                <p className="mt-1 text-sm text-slate-500">
                  Create a blood request for a patient on the{' '}
                  <Link to="/hospital/patients" className="font-medium text-brand-700 hover:underline">
                    Patients
                  </Link>{' '}
                  page.
                </p>
              </div>
            ) : (
              <Table
                caption="Open requests by urgency"
                columns={columns}
                rows={open}
                rowKey={(r) => r.id}
                loading={loading}
              />
            )}
          </section>
        </>
      )}
    </div>
  )
}

function BloodType({ patient }: { patient: PatientOut | undefined }) {
  if (!patient) return <span className="text-slate-400">—</span>
  return (
    <span className="rounded bg-brand-100 px-2 py-0.5 font-semibold text-brand-700">
      {patient.blood_type}
    </span>
  )
}

// "1 of 2 units covered": units whose donor was contacted or has donated. Suggested
// donors have not been called yet, so they are shown separately and not counted.
function Progress({
  request,
  query,
}: {
  request: RequestOut
  query: UseQueryResult<RequestSuggestionsOut> | undefined
}) {
  if (!query || query.isPending) return <span className="text-slate-400">Loading…</span>
  if (query.isError) return <span className="text-brand-700">Could not load</span>

  const donors = query.data.suggestions
  const covered = Math.min(
    request.units,
    donors.filter((d) => d.status === 'contacted' || d.status === 'donated').length,
  )
  const suggested = donors.filter((d) => d.status === 'suggested').length
  const tone =
    covered >= request.units ? 'text-emerald-700' : covered > 0 ? 'text-amber-800' : 'text-slate-700'
  return (
    <div>
      <span className={`font-medium ${tone}`}>
        {covered} of {request.units} {request.units === 1 ? 'unit' : 'units'} covered
      </span>
      {suggested > 0 && (
        <span className="block text-xs text-slate-500">
          {suggested} suggested, not contacted yet
        </span>
      )}
    </div>
  )
}

function StatCard({
  label,
  value,
  to,
  href,
  tone,
  emphasis = false,
}: {
  label: string
  value: string
  // A page in the app, or an anchor on this page.
  to?: string
  href?: string
  tone?: 'danger'
  emphasis?: boolean
}) {
  const body: ReactNode = (
    <>
      <p className="text-sm text-slate-500">{label}</p>
      <p
        className={`mt-1 text-2xl font-semibold tabular-nums ${tone === 'danger' ? 'text-brand-700' : 'text-slate-900'}`}
      >
        {value}
      </p>
    </>
  )
  const className = `block rounded-lg border bg-white p-4 ${
    emphasis ? 'border-brand-600/40' : 'border-slate-200'
  } ${to || href ? 'transition-colors hover:border-brand-600 hover:bg-brand-50' : ''}`
  if (to) {
    return (
      <Link to={to} className={className}>
        {body}
      </Link>
    )
  }
  if (href) {
    return (
      <a href={href} className={className}>
        {body}
      </a>
    )
  }
  return <div className={className}>{body}</div>
}
