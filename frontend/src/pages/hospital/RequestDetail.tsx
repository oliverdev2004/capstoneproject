import { useState, type ReactNode } from 'react'
import { Link, useParams } from 'react-router-dom'

import { errorMessage } from '../../api/client'
import { MatchQuality } from '../../components/hospital/MatchQuality'
import { RequiredBy } from '../../components/hospital/RequiredBy'
import { UnfilledReasons } from '../../components/hospital/UnfilledReasons'
import {
  Button,
  ConfirmDialog,
  RequestStatusBadge,
  StatusBadge,
  Table,
  UrgencyBadge,
  type Column,
} from '../../components/ui'
import {
  usePatients,
  useRequest,
  useRunMatching,
  useSuggestions,
  useUpdateMatchStatus,
} from '../../hooks/useHospital'
import { formatDate } from '../../lib/dates'
import type { DonorSuggestionOut, RequestOut } from '../../types'

// The two status changes that cannot be taken back, so they are confirmed first.
type Pending = { kind: 'donated' | 'declined'; donor: DonorSuggestionOut }

// One request: its details, the donors matched to it in rank order, and the controls to
// record contacting them and their donations.
export function RequestDetail() {
  const { requestId = '' } = useParams()
  const request = useRequest(requestId)

  if (request.isPending) return <p className="text-slate-500">Loading the request…</p>
  if (request.isError) {
    return (
      <p role="alert" className="text-brand-700">
        {errorMessage(request.error, 'Could not load the request')}
      </p>
    )
  }
  // useRequest gives null when this hospital has no request with this id. The donors are
  // only loaded once the request is known to exist.
  if (!request.data) {
    return (
      <section className="rounded-lg border border-dashed border-slate-300 bg-white p-8 text-center">
        <h1 className="text-xl font-semibold">Request not found</h1>
        <p className="mt-2 text-slate-500">
          This request does not exist, or it belongs to another hospital.
        </p>
        <Link
          to="/hospital/patients"
          className="mt-4 inline-block font-medium text-brand-700 hover:underline"
        >
          Back to patients
        </Link>
      </section>
    )
  }
  return <RequestView request={request.data} />
}

function RequestView({ request }: { request: RequestOut }) {
  const patients = usePatients()
  const suggestions = useSuggestions(request.id)
  const updateStatus = useUpdateMatchStatus()
  const run = useRunMatching()
  const [pending, setPending] = useState<Pending | null>(null)

  const patient = patients.data?.find((p) => p.id === request.patient_id)
  const isOpen = request.status === 'open'
  const donors = suggestions.data?.suggestions ?? []
  const donated = donors.filter((d) => d.status === 'donated').length
  // Units with no donor at all. Declined donors are not listed, so this is the same number
  // a run reports in unmatched_units, and it stays right after later status changes.
  const unfilled = isOpen ? Math.max(0, request.units - donors.length) : 0

  const setStatus = (donor: DonorSuggestionOut, status: 'contacted' | 'donated' | 'declined') =>
    updateStatus.mutate(
      { matchId: donor.match_id, status },
      { onSuccess: () => setPending(null) },
    )

  const confirm = (next: Pending) => {
    updateStatus.reset()
    setPending(next)
  }

  // A failed quick action ("Mark contacted") is shown on its row; a confirmed one in its
  // dialog.
  const rowError = (donor: DonorSuggestionOut) =>
    !pending && updateStatus.isError && updateStatus.variables?.matchId === donor.match_id
      ? errorMessage(updateStatus.error, 'Could not change the status')
      : null

  const columns: Column<DonorSuggestionOut>[] = [
    {
      key: 'rank',
      header: 'Rank',
      className: 'w-14',
      cell: (donor) => (
        <span className="inline-flex h-7 w-7 items-center justify-center rounded-full bg-slate-100 font-semibold text-slate-700">
          {donors.indexOf(donor) + 1}
        </span>
      ),
    },
    {
      key: 'donor',
      header: 'Donor',
      cell: (donor) => (
        <div>
          <p className="font-medium text-slate-900">{donor.full_name}</p>
          <p className="text-xs text-slate-500">
            {donor.last_donated_on
              ? `Last donated ${formatDate(donor.last_donated_on)}`
              : 'No donation recorded'}
          </p>
        </div>
      ),
    },
    {
      key: 'blood',
      header: 'Blood',
      cell: (donor) => <span className="font-semibold text-brand-700">{donor.blood_type}</span>,
    },
    {
      key: 'distance',
      header: 'Distance',
      className: 'whitespace-nowrap tabular-nums',
      cell: (donor) => `${donor.distance_km.toFixed(1)} km`,
    },
    {
      key: 'quality',
      header: 'Match quality',
      className: 'whitespace-nowrap',
      cell: (donor) => <MatchQuality score={donor.score} />,
    },
    {
      key: 'phone',
      header: 'Phone',
      className: 'whitespace-nowrap',
      cell: (donor) => (
        <a
          href={`tel:${donor.phone}`}
          className="font-medium text-brand-700 tabular-nums hover:underline"
        >
          {donor.phone}
        </a>
      ),
    },
    { key: 'status', header: 'Status', cell: (donor) => <StatusBadge status={donor.status} /> },
    ...(isOpen
      ? [
          {
            key: 'actions',
            header: <span className="sr-only">Actions</span>,
            cell: (donor: DonorSuggestionOut) => (
              <StatusActions
                donor={donor}
                busy={updateStatus.isPending}
                error={rowError(donor)}
                onContacted={() => setStatus(donor, 'contacted')}
                onDonated={() => confirm({ kind: 'donated', donor })}
                onDeclined={() => confirm({ kind: 'declined', donor })}
              />
            ),
          },
        ]
      : []),
  ]

  return (
    <div className="space-y-6">
      <header className="space-y-3 rounded-lg border border-slate-200 bg-white p-5">
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div>
            <p className="text-sm text-slate-500">Blood request for</p>
            <h1 className="text-2xl font-semibold">{patient?.full_name ?? 'Patient'}</h1>
          </div>
          <RequestStatusBadge status={request.status} />
        </div>
        <dl className="flex flex-wrap gap-x-8 gap-y-3 text-sm">
          <Fact label="Blood type">
            <span className="rounded bg-brand-100 px-2 py-0.5 font-semibold text-brand-700">
              {patient?.blood_type ?? suggestions.data?.patient_blood_type ?? '—'}
            </span>
          </Fact>
          <Fact label="Urgency">
            <UrgencyBadge urgency={request.urgency} />
          </Fact>
          <Fact label="Units needed">
            {request.units} ({donated} donated)
          </Fact>
          <Fact label="Needed by">
            {request.required_by ? (
              <RequiredBy date={request.required_by} open={isOpen} />
            ) : (
              <span className="text-slate-500">No date</span>
            )}
          </Fact>
          <Fact label="Created">{formatDate(request.created_at.slice(0, 10))}</Fact>
        </dl>
      </header>

      {!isOpen && (
        <p role="status" className="rounded-md bg-slate-100 px-4 py-3 text-slate-700">
          {request.status === 'fulfilled'
            ? 'This request is fulfilled: every unit has been donated. No further changes can be made.'
            : 'This request was cancelled. No further changes can be made.'}
        </p>
      )}

      <section className="space-y-3">
        <div className="flex flex-wrap items-end justify-between gap-3">
          <div>
            <h2 className="text-lg font-semibold">Matched donors</h2>
            <p className="text-sm text-slate-500">
              Ranked best first. Match quality combines distance, blood-type fit and time since
              the last donation; higher is better. Call a donor, then record what happened.
            </p>
          </div>
          {isOpen && (
            <Button
              variant="secondary"
              onClick={() => run.mutate({ request_ids: [request.id] })}
              loading={run.isPending}
            >
              {run.isPending ? 'Matching…' : 'Run matching for this request'}
            </Button>
          )}
        </div>

        {run.isError && (
          <p role="alert" className="rounded-md bg-brand-50 px-3 py-2 text-sm text-brand-700">
            {errorMessage(run.error, 'Matching failed')}
          </p>
        )}
        {run.isSuccess && (
          <p role="status" className="rounded-md bg-emerald-50 px-3 py-2 text-sm text-emerald-800">
            {run.data.patient_unit_count === 0
              ? 'Every unit already has a contacted donor, so there was nothing to match.'
              : `Matching found a donor for ${run.data.matched_units} of the ${run.data.patient_unit_count} ${
                  run.data.patient_unit_count === 1 ? 'unit' : 'units'
                } still needing one.`}
          </p>
        )}

        {suggestions.isError ? (
          <p role="alert" className="text-brand-700">
            {errorMessage(suggestions.error, 'Could not load the donors')}
          </p>
        ) : (
          <Table
            caption="Matched donors"
            columns={columns}
            rows={donors}
            rowKey={(donor) => donor.match_id}
            loading={suggestions.isPending}
            emptyMessage={
              isOpen
                ? 'No donors matched yet. Run matching to find donors for this request.'
                : 'No donors were recorded for this request.'
            }
          />
        )}

        {isOpen && suggestions.isSuccess && unfilled > 0 && <UnfilledReasons units={unfilled} />}
      </section>

      <ConfirmDialog
        open={pending?.kind === 'donated'}
        title="Record this donation?"
        confirmLabel="Mark donated"
        loading={updateStatus.isPending}
        error={updateStatus.isError ? errorMessage(updateStatus.error, 'Could not record the donation') : undefined}
        onClose={() => setPending(null)}
        onConfirm={() => pending && setStatus(pending.donor, 'donated')}
      >
        {pending?.kind === 'donated' && (
          <p>
            <span className="font-medium">{pending.donor.full_name}</span> will be recorded as
            having donated today. This starts their 56-day wait before they can donate again and
            removes them from other requests’ suggestions. It cannot be undone.
          </p>
        )}
      </ConfirmDialog>

      <ConfirmDialog
        open={pending?.kind === 'declined'}
        title="Mark this donor as declined?"
        confirmLabel="Mark declined"
        loading={updateStatus.isPending}
        error={updateStatus.isError ? errorMessage(updateStatus.error, 'Could not change the status') : undefined}
        onClose={() => setPending(null)}
        onConfirm={() => pending && setStatus(pending.donor, 'declined')}
      >
        {pending?.kind === 'declined' && (
          <p>
            <span className="font-medium">{pending.donor.full_name}</span> will be removed from
            this request and not suggested for it again. Run matching to find another donor for
            the unit. This cannot be undone.
          </p>
        )}
      </ConfirmDialog>
    </div>
  )
}

// Only the next valid step: suggested -> contacted, contacted -> donated or declined.
function StatusActions({
  donor,
  busy,
  error,
  onContacted,
  onDonated,
  onDeclined,
}: {
  donor: DonorSuggestionOut
  busy: boolean
  error: string | null
  onContacted: () => void
  onDonated: () => void
  onDeclined: () => void
}) {
  let buttons: ReactNode = null
  if (donor.status === 'suggested') {
    buttons = (
      <Button size="sm" variant="secondary" onClick={onContacted} disabled={busy}>
        Mark contacted
      </Button>
    )
  } else if (donor.status === 'contacted') {
    buttons = (
      <>
        <Button size="sm" onClick={onDonated} disabled={busy}>
          Mark donated
        </Button>
        <Button size="sm" variant="danger" onClick={onDeclined} disabled={busy}>
          Mark declined
        </Button>
      </>
    )
  }
  if (!buttons && !error) return null
  return (
    <div className="space-y-1">
      <div className="flex justify-end gap-2 whitespace-nowrap">{buttons}</div>
      {error && (
        <p role="alert" className="max-w-64 text-right text-xs text-brand-700">
          {error}
        </p>
      )}
    </div>
  )
}

function Fact({ label, children }: { label: string; children: ReactNode }) {
  return (
    <div>
      <dt className="text-slate-500">{label}</dt>
      <dd className="mt-0.5 font-medium">{children}</dd>
    </div>
  )
}
