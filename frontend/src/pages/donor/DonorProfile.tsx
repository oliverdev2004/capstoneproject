import { useState, type ReactNode } from 'react'

import { errorMessage } from '../../api/client'
import { EditProfileForm } from '../../components/donor/EditProfileForm'
import { EligibilityCard } from '../../components/donor/EligibilityCard'
import { useMyDonor, useMyEligibility } from '../../hooks/useDonor'
import { formatDate } from '../../lib/dates'
import { ageOn } from '../../lib/eligibility'

// The donor's home page: whether they can donate, and their profile.
export function DonorProfile() {
  const donor = useMyDonor()
  const eligibility = useMyEligibility()
  const [editing, setEditing] = useState(false)

  if (donor.isPending || eligibility.isPending) {
    return <p className="text-slate-500">Loading your profile…</p>
  }
  if (donor.isError || eligibility.isError) {
    return (
      <div className="space-y-3">
        <p role="alert" className="text-brand-700">
          {errorMessage(donor.error ?? eligibility.error, 'Could not load your profile')}
        </p>
        <button
          type="button"
          onClick={() => {
            void donor.refetch()
            void eligibility.refetch()
          }}
          className="rounded-md border border-slate-300 px-3 py-1.5 font-medium text-slate-700 hover:bg-slate-100"
        >
          Try again
        </button>
      </div>
    )
  }

  const d = donor.data
  return (
    <div className="space-y-6">
      <h1 className="text-2xl font-semibold">Hello, {d.full_name.split(' ')[0]}</h1>

      <EligibilityCard eligibility={eligibility.data} />

      <section className="rounded-lg border border-slate-200 bg-white p-5">
        <div className="mb-4 flex items-center justify-between gap-4">
          <h2 className="text-lg font-semibold">Your profile</h2>
          {!editing && (
            <button
              type="button"
              onClick={() => setEditing(true)}
              className="rounded-md border border-slate-300 px-3 py-1.5 text-sm font-medium text-slate-700 hover:bg-slate-100"
            >
              Edit
            </button>
          )}
        </div>

        <dl className="grid gap-x-6 gap-y-4 sm:grid-cols-3">
          <Detail label="Name">{d.full_name}</Detail>
          <Detail label="Blood type">
            <span className="rounded bg-brand-100 px-2 py-0.5 font-semibold text-brand-700">
              {d.blood_type}
            </span>
          </Detail>
          <Detail label="Date of birth">
            {formatDate(d.date_of_birth)} ({ageOn(d.date_of_birth)} years)
          </Detail>
          {!editing && <Detail label="Weight">{d.weight_kg} kg</Detail>}
          <Detail label="Last donation">
            {d.last_donated_on ? formatDate(d.last_donated_on) : 'None recorded'}
          </Detail>
          {!editing && (
            <Detail label="Location">
              {d.latitude.toFixed(5)}, {d.longitude.toFixed(5)}
            </Detail>
          )}
        </dl>

        {editing && (
          <div className="mt-6 border-t border-slate-200 pt-6">
            <EditProfileForm donor={d} onDone={() => setEditing(false)} />
          </div>
        )}

        {!editing && (
          <p className="mt-4 text-sm text-slate-500">
            Name, date of birth and blood type cannot be changed after signup. Your last donation
            is recorded by the hospital when you donate.
          </p>
        )}
      </section>
    </div>
  )
}

function Detail({ label, children }: { label: string; children: ReactNode }) {
  return (
    <div>
      <dt className="text-sm text-slate-500">{label}</dt>
      <dd className="mt-0.5 font-medium">{children}</dd>
    </div>
  )
}
