import { errorMessage } from '../../api/client'
import { useMyDonor, useUpdateMyDonor } from '../../hooks/useDonor'

// Lets the donor pause and resume being suggested to hospitals, for example while ill
// or travelling.
export function DonorAvailability() {
  const donor = useMyDonor()
  const update = useUpdateMyDonor()

  if (donor.isPending) return <p className="text-slate-500">Loading…</p>
  if (donor.isError) {
    return (
      <p role="alert" className="text-brand-700">
        {errorMessage(donor.error, 'Could not load your availability')}
      </p>
    )
  }

  const available = donor.data.is_available
  const toggle = () => update.mutate({ is_available: !available })

  return (
    <div className="space-y-4">
      <h1 className="text-2xl font-semibold">Availability</h1>

      <section className="rounded-lg border border-slate-200 bg-white p-5">
        <div className="flex flex-wrap items-center justify-between gap-4">
          <div>
            <p className="font-semibold">
              {available ? 'You are available to donate' : 'You are not available'}
            </p>
            <p className="mt-1 text-sm text-slate-600">
              {available
                ? 'Hospitals can be shown your name and number when a nearby patient needs your blood type.'
                : 'Hospitals will not be shown you as a possible donor until you turn this back on.'}
            </p>
          </div>

          <button
            type="button"
            role="switch"
            aria-checked={available}
            aria-label="Available to donate"
            onClick={toggle}
            disabled={update.isPending}
            className={`relative inline-flex h-7 w-12 shrink-0 items-center rounded-full transition-colors disabled:opacity-60 ${
              available ? 'bg-emerald-500' : 'bg-slate-300'
            }`}
          >
            <span
              className={`inline-block h-5 w-5 rounded-full bg-white shadow transition-transform ${
                available ? 'translate-x-6' : 'translate-x-1'
              }`}
            />
          </button>
        </div>

        {update.isError && (
          <p role="alert" className="mt-3 text-sm text-brand-700">
            {errorMessage(update.error, 'Could not change your availability')}
          </p>
        )}
      </section>

      <p className="text-sm text-slate-500">
        Turn this off while you are ill, travelling or otherwise unable to donate. It does not
        change your 56-day wait after a donation, which ends on its own.
      </p>
    </div>
  )
}
