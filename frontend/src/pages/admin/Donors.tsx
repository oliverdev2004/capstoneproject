import { useEffect, useState, type ReactNode } from 'react'

import type { DonorListParams } from '../../api/admin'
import { errorMessage } from '../../api/client'
import { Badge, Button, Input, Select, Spinner, Table, type Column } from '../../components/ui'
import { useAdminDonorContact, useAdminDonors, useAdminDonorSummary } from '../../hooks/useAdmin'
import { formatDate } from '../../lib/dates'
import { BLOOD_TYPES } from '../../lib/enums'
import type { AdminDonorOut, AdminDonorSummary, BloodType } from '../../types'

const PAGE_SIZE = 25
const SEARCH_DELAY_MS = 300

// "" means "any" in the yes/no filters.
type YesNo = '' | 'yes' | 'no'
const toBool = (value: YesNo) => (value === '' ? undefined : value === 'yes')

// Every donor in the system: counts at the top, then a filtered, paged list. Phone
// numbers are only fetched when the admin asks for one.
export function Donors() {
  const [bloodType, setBloodType] = useState<BloodType | ''>('')
  const [available, setAvailable] = useState<YesNo>('')
  const [eligible, setEligible] = useState<YesNo>('')
  const [searchText, setSearchText] = useState('')
  const search = useDebounced(searchText.trim(), SEARCH_DELAY_MS)
  const [page, setPage] = useState(1)

  const params: DonorListParams = {
    page,
    pageSize: PAGE_SIZE,
    bloodType: bloodType || undefined,
    available: toBool(available),
    eligible: toBool(eligible),
    search: search || undefined,
  }
  const donors = useAdminDonors(params)
  const summary = useAdminDonorSummary()

  // Any change to the filters starts again from the first page.
  const [filterKey, setFilterKey] = useState('')
  const currentKey = `${bloodType}|${available}|${eligible}|${search}`
  if (filterKey !== currentKey) {
    setFilterKey(currentKey)
    setPage(1)
  }

  const filtered = !!(bloodType || available || eligible || search)
  const clearFilters = () => {
    setBloodType('')
    setAvailable('')
    setEligible('')
    setSearchText('')
  }

  const total = donors.data?.total ?? 0
  const pageCount = Math.max(1, Math.ceil(total / PAGE_SIZE))
  const shownPage = donors.data?.page ?? page
  const first = total === 0 ? 0 : (shownPage - 1) * PAGE_SIZE + 1
  const last = Math.min(total, shownPage * PAGE_SIZE)

  const columns: Column<AdminDonorOut>[] = [
    {
      key: 'name',
      header: 'Donor',
      className: 'min-w-36',
      cell: (d) => (
        <div>
          <p className="font-medium text-slate-900">{d.full_name}</p>
          {!d.account_active && <p className="text-xs text-brand-700">Account deactivated</p>}
        </div>
      ),
    },
    {
      key: 'blood',
      header: 'Blood',
      cell: (d) => (
        <span className="rounded bg-brand-100 px-2 py-0.5 font-semibold text-brand-700">
          {d.blood_type}
        </span>
      ),
    },
    {
      key: 'available',
      header: 'Available',
      cell: (d) =>
        d.is_available ? <Badge tone="success">Available</Badge> : <Badge tone="muted">Unavailable</Badge>,
    },
    { key: 'eligible', header: 'Eligible', cell: (d) => <Eligibility donor={d} /> },
    {
      key: 'last',
      header: 'Last donation',
      cell: (d) =>
        d.last_donated_on ? formatDate(d.last_donated_on) : <span className="text-slate-500">None</span>,
    },
    {
      key: 'donations',
      header: 'Donations',
      className: 'text-right tabular-nums',
      cell: (d) => d.donation_count,
    },
    { key: 'area', header: 'Area', cell: (d) => <Area donor={d} /> },
    {
      key: 'phone',
      header: 'Phone',
      className: 'whitespace-nowrap',
      // Keyed by donor, so a revealed number never moves to another row.
      cell: (d) => <PhoneReveal key={d.id} donor={d} />,
    },
  ]

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-semibold">Donors</h1>
        <p className="text-sm text-slate-500">Every donor registered in the system.</p>
      </div>

      <SummaryCards summary={summary.data} loading={summary.isPending} failed={summary.isError} />

      <section className="space-y-3" aria-label="Donor list">
        <div className="grid gap-3 rounded-lg border border-slate-200 bg-white p-4 sm:grid-cols-2 lg:grid-cols-4">
          <Input
            label="Search by name"
            type="search"
            placeholder="e.g. Rami"
            value={searchText}
            onChange={(e) => setSearchText(e.target.value)}
          />
          <Select
            label="Blood type"
            placeholder="All"
            value={bloodType}
            onChange={(e) => setBloodType(e.target.value as BloodType | '')}
          >
            {BLOOD_TYPES.map((type) => (
              <option key={type} value={type}>
                {type}
              </option>
            ))}
          </Select>
          <Select
            label="Available"
            placeholder="All"
            value={available}
            onChange={(e) => setAvailable(e.target.value as YesNo)}
          >
            <option value="yes">Available</option>
            <option value="no">Unavailable</option>
          </Select>
          <Select
            label="Eligible now"
            placeholder="All"
            value={eligible}
            onChange={(e) => setEligible(e.target.value as YesNo)}
          >
            <option value="yes">Eligible now</option>
            <option value="no">Not eligible</option>
          </Select>
        </div>

        {donors.isError ? (
          <div className="space-y-3">
            <p role="alert" className="text-brand-700">
              {errorMessage(donors.error, 'Could not load the donors')}
            </p>
            <Button variant="secondary" onClick={() => void donors.refetch()}>
              Try again
            </Button>
          </div>
        ) : (
          <>
            <div className="flex min-h-6 flex-wrap items-center justify-between gap-2 text-sm text-slate-600">
              <p aria-live="polite">
                {donors.data &&
                  (total === 0
                    ? 'No donors to show'
                    : `Showing ${first}–${last} of ${total} ${total === 1 ? 'donor' : 'donors'}`)}
              </p>
              {donors.isPlaceholderData && (
                <span className="inline-flex items-center gap-2 text-slate-500" role="status">
                  <Spinner /> Updating…
                </span>
              )}
            </div>

            <div className={donors.isPlaceholderData ? 'opacity-60 transition-opacity' : ''}>
              <Table
                caption="Donors"
                columns={columns}
                rows={donors.data?.items}
                rowKey={(d) => d.id}
                loading={donors.isPending}
                emptyMessage={
                  filtered ? (
                    <>
                      <span className="block font-medium text-slate-700">No donors match these filters</span>
                      <Button size="sm" variant="ghost" onClick={clearFilters} className="mt-2">
                        Clear filters
                      </Button>
                    </>
                  ) : (
                    <>
                      <span className="block font-medium text-slate-700">No donors yet</span>
                      Donors appear here once they sign up.
                    </>
                  )
                }
              />
            </div>

            {total > PAGE_SIZE && (
              <nav aria-label="Pages" className="flex items-center justify-end gap-3 text-sm">
                <Button
                  size="sm"
                  variant="secondary"
                  onClick={() => setPage((p) => Math.max(1, p - 1))}
                  disabled={page <= 1}
                >
                  Previous
                </Button>
                <span className="tabular-nums text-slate-600">
                  Page {page} of {pageCount}
                </span>
                <Button
                  size="sm"
                  variant="secondary"
                  onClick={() => setPage((p) => Math.min(pageCount, p + 1))}
                  disabled={page >= pageCount}
                >
                  Next
                </Button>
              </nav>
            )}
          </>
        )}
      </section>
    </div>
  )
}

function SummaryCards({
  summary,
  loading,
  failed,
}: {
  summary: AdminDonorSummary | undefined
  loading: boolean
  failed: boolean
}) {
  const value = (n: number | undefined) => (loading ? '…' : failed || n === undefined ? '—' : String(n))
  return (
    <section aria-label="Donor counts" className="space-y-3">
      <div className="grid gap-3 sm:grid-cols-3">
        <StatCard label="Total donors" value={value(summary?.total)} />
        <StatCard label="Available" value={value(summary?.available)} />
        <StatCard label="Eligible now" value={value(summary?.eligible)} />
      </div>
      {failed && (
        <p role="alert" className="text-sm text-brand-700">
          Could not load the donor counts.
        </p>
      )}
      {summary && (
        <ul className="flex flex-wrap gap-2" aria-label="Donors per blood type">
          {summary.by_blood_type.map(({ blood_type, count }) => (
            <li
              key={blood_type}
              className="flex items-center gap-2 rounded-md border border-slate-200 bg-white px-3 py-1.5 text-sm"
            >
              <span className="font-semibold text-brand-700">{blood_type}</span>
              <span className="tabular-nums text-slate-700">{count}</span>
            </li>
          ))}
        </ul>
      )}
    </section>
  )
}

function StatCard({ label, value }: { label: string; value: string }) {
  return (
    <div className="rounded-lg border border-slate-200 bg-white p-4">
      <p className="text-sm text-slate-500">{label}</p>
      <p className="mt-1 text-2xl font-semibold tabular-nums text-slate-900">{value}</p>
    </div>
  )
}

function Eligibility({ donor }: { donor: AdminDonorOut }) {
  if (donor.eligible) return <Badge tone="success">Eligible now</Badge>
  let detail: ReactNode = null
  if (donor.eligibility_status === 'not_eligible') {
    detail = 'Age or weight outside the limits'
  } else if (donor.next_eligible_on) {
    detail = `From ${formatDate(donor.next_eligible_on)}`
  } else if (!donor.is_available) {
    detail = 'Marked unavailable'
  }
  return (
    <div className="space-y-0.5">
      <Badge tone={donor.eligibility_status === 'not_eligible' ? 'danger' : 'warning'}>
        Not eligible
      </Badge>
      {detail && <p className="text-xs text-slate-500">{detail}</p>}
    </div>
  )
}

// The nearest hospital and distance; the rounded coordinates are in the tooltip.
function Area({ donor }: { donor: AdminDonorOut }) {
  const coords = `About ${donor.approx_latitude.toFixed(1)}, ${donor.approx_longitude.toFixed(1)}`
  if (donor.nearest_hospital === null || donor.nearest_hospital_km === null) {
    return <span className="tabular-nums">{coords}</span>
  }
  return (
    <div title={coords}>
      <p>{donor.nearest_hospital}</p>
      <p className="text-xs text-slate-500 tabular-nums">
        {donor.nearest_hospital_km.toFixed(1)} km away
      </p>
    </div>
  )
}

// Fetches this donor's number only after the click, and shows it for this row only.
function PhoneReveal({ donor }: { donor: AdminDonorOut }) {
  const [requested, setRequested] = useState(false)
  const contact = useAdminDonorContact(donor.id, requested)

  if (!requested) {
    return (
      <Button size="sm" variant="secondary" onClick={() => setRequested(true)}>
        Show phone
      </Button>
    )
  }
  if (contact.isPending) {
    return (
      <span className="inline-flex items-center gap-2 text-slate-500" role="status">
        <Spinner /> Loading…
      </span>
    )
  }
  if (contact.isError) {
    return (
      <div className="space-y-1">
        <p role="alert" className="text-xs text-brand-700">
          {errorMessage(contact.error, 'Could not load the number')}
        </p>
        <Button size="sm" variant="ghost" onClick={() => void contact.refetch()}>
          Try again
        </Button>
      </div>
    )
  }
  return (
    <a
      href={`tel:${contact.data.phone}`}
      className="font-medium text-brand-700 tabular-nums hover:underline"
      aria-label={`Call ${donor.full_name} on ${contact.data.phone}`}
    >
      {contact.data.phone}
    </a>
  )
}

// The value, once it has stopped changing for `delay` ms.
function useDebounced<T>(value: T, delay: number): T {
  const [debounced, setDebounced] = useState(value)
  useEffect(() => {
    const timer = window.setTimeout(() => setDebounced(value), delay)
    return () => window.clearTimeout(timer)
  }, [value, delay])
  return debounced
}
