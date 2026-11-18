import { useMemo } from 'react'
import { Link } from 'react-router-dom'

import { errorMessage } from '../../api/client'
import { RequiredBy } from '../../components/hospital/RequiredBy'
import { UnfilledReasons } from '../../components/hospital/UnfilledReasons'
import { Button, Table, UrgencyBadge, type Column } from '../../components/ui'
import { usePatients, useRequests, useRunMatching } from '../../hooks/useHospital'
import type { MatchingRunOut, PatientOut, RequestOut, Urgency } from '../../types'

// The order the matcher serves requests in: most urgent first, then oldest first.
const URGENCY_RANK: Record<Urgency, number> = { critical: 0, urgent: 1, routine: 2 }

// Runs the matcher over every open request of this hospital.
export function RunMatching() {
  const requests = useRequests()
  const patients = usePatients()
  const run = useRunMatching()

  const patientsById = useMemo(
    () => new Map((patients.data ?? []).map((p) => [p.id, p])),
    [patients.data],
  )
  const openRequests = useMemo(
    () =>
      (requests.data ?? [])
        .filter((r) => r.status === 'open')
        .sort(
          (a, b) =>
            URGENCY_RANK[a.urgency] - URGENCY_RANK[b.urgency] ||
            a.created_at.localeCompare(b.created_at),
        ),
    [requests.data],
  )

  // Units without a donor after the last run, by request.
  const unfilledById = useMemo(
    () => new Map((run.data?.unmatched_units ?? []).map((u) => [u.request_id, u.units_unfilled])),
    [run.data],
  )
  const loading = requests.isPending || patients.isPending
  const loadError = requests.error ?? patients.error

  const columns: Column<RequestOut>[] = [
    {
      key: 'patient',
      header: 'Patient',
      cell: (r) => <PatientCell patient={patientsById.get(r.patient_id)} />,
    },
    {
      key: 'blood',
      header: 'Blood type',
      className: 'whitespace-nowrap',
      cell: (r) => (
        <span className="rounded bg-brand-100 px-2 py-0.5 font-semibold text-brand-700">
          {patientsById.get(r.patient_id)?.blood_type ?? '—'}
        </span>
      ),
    },
    { key: 'urgency', header: 'Urgency', cell: (r) => <UrgencyBadge urgency={r.urgency} /> },
    {
      key: 'units',
      header: 'Units',
      className: 'whitespace-nowrap',
      cell: (r) => (
        <div>
          <span>{r.units}</span>
          {r.required_by && (
            <div className="text-xs">
              <RequiredBy date={r.required_by} open />
            </div>
          )}
        </div>
      ),
    },
    ...(run.data
      ? [
          {
            key: 'result',
            header: 'Last run',
            className: 'whitespace-nowrap',
            cell: (r: RequestOut) => <RunResult request={r} unfilled={unfilledById.get(r.id) ?? 0} />,
          },
        ]
      : []),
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
      <div className="space-y-2">
        <h1 className="text-2xl font-semibold">Run matching</h1>
        <p className="max-w-3xl text-slate-600">
          Matching looks at every open request and every eligible, available donor within 50 km,
          and finds the best donor for each unit across all requests at once. It prefers nearby
          donors with the same blood type who have not donated recently, and serves critical
          requests before urgent and routine ones. Running it again replaces the earlier
          suggestions; donors you have already contacted are kept.
        </p>
      </div>

      {loadError ? (
        <p role="alert" className="text-brand-700">
          {errorMessage(loadError, 'Could not load the requests')}
        </p>
      ) : (
        <section className="flex flex-wrap items-center justify-between gap-4 rounded-lg border border-slate-200 bg-white p-5">
          <div>
            <p className="text-3xl font-semibold tabular-nums">{loading ? '…' : openRequests.length}</p>
            <p className="text-sm text-slate-600">
              open {openRequests.length === 1 ? 'request' : 'requests'} to match
            </p>
          </div>
          <Button
            onClick={() => run.mutate({})}
            loading={run.isPending}
            disabled={loading || openRequests.length === 0}
          >
            {run.isPending ? 'Matching…' : 'Run matching'}
          </Button>
        </section>
      )}

      {run.isError && (
        <p role="alert" className="rounded-md bg-brand-50 px-3 py-2 text-sm text-brand-700">
          {errorMessage(run.error, 'Matching failed')}
        </p>
      )}

      {run.data && <RunSummary result={run.data} />}

      {!loading && !loadError && openRequests.length === 0 ? (
        <section className="rounded-lg border border-dashed border-slate-300 bg-white p-8 text-center">
          <p className="font-medium">No open requests</p>
          <p className="mt-1 text-sm text-slate-500">
            Create a blood request from the{' '}
            <Link to="/hospital/patients" className="font-medium text-brand-700 hover:underline">
              Patients
            </Link>{' '}
            page, then come back to match it.
          </p>
        </section>
      ) : (
        !loadError && (
          <Table
            caption="Open requests"
            columns={columns}
            rows={openRequests}
            rowKey={(r) => r.id}
            loading={loading}
          />
        )
      )}
    </div>
  )
}

function PatientCell({ patient }: { patient: PatientOut | undefined }) {
  return <span className="font-medium text-slate-900">{patient?.full_name ?? 'Unknown patient'}</span>
}

function RunSummary({ result }: { result: MatchingRunOut }) {
  const unfilled = result.unmatched_units.reduce((sum, u) => sum + u.units_unfilled, 0)

  // Every open request already had donors contacted for all its units.
  if (result.patient_unit_count === 0) {
    return (
      <section role="status" className="rounded-lg border border-slate-200 bg-white p-5">
        <p className="font-medium">Nothing left to match</p>
        <p className="mt-1 text-sm text-slate-600">
          Every unit of every open request already has a contacted donor.
        </p>
      </section>
    )
  }

  return (
    <section role="status" className="space-y-4">
      <div className="grid gap-4 sm:grid-cols-3">
        <Stat label="Units matched" value={`${result.matched_units} of ${result.patient_unit_count}`} />
        <Stat label="Units without a donor" value={String(unfilled)} />
        <Stat label="Eligible donors considered" value={String(result.candidate_count)} />
      </div>
      {unfilled > 0 && <UnfilledReasons units={unfilled} />}
    </section>
  )
}

function Stat({ label, value }: { label: string; value: string }) {
  return (
    <div className="rounded-lg border border-slate-200 bg-white p-4">
      <p className="text-sm text-slate-500">{label}</p>
      <p className="mt-1 text-2xl font-semibold tabular-nums">{value}</p>
    </div>
  )
}

// Units with a donor (suggested, contacted or donated) out of those requested.
function RunResult({ request, unfilled }: { request: RequestOut; unfilled: number }) {
  const covered = request.units - unfilled
  return (
    <span className={unfilled > 0 ? 'font-medium text-amber-800' : 'text-emerald-700'}>
      {covered} of {request.units} {request.units === 1 ? 'unit' : 'units'} matched
    </span>
  )
}
