// Why matching can leave units without a donor, in plain words. The rules come from
// the backend's candidate search and cost function (app/services/matching_service.py,
// app/matching/cost.py).
export function UnfilledReasons({ units }: { units: number }) {
  return (
    <div className="rounded-lg border border-amber-200 bg-amber-50 p-4 text-sm text-amber-900">
      <p className="font-medium">
        {units} {units === 1 ? 'unit has' : 'units have'} no donor yet. Common reasons:
      </p>
      <ul className="mt-2 list-disc space-y-1 pl-5">
        <li>No donor with a compatible blood type lives within 50 km of the hospital.</li>
        <li>
          Compatible donors nearby donated in the last 56 days, or are marked unavailable, or
          fall outside the age and weight limits.
        </li>
        <li>
          There are not enough donors for every unit. Donors already contacted for another open
          request are not offered again, more urgent requests are served first, and a donor who
          declined a request is not suggested for it again.
        </li>
      </ul>
      <p className="mt-2">
        Run matching again later: new donors sign up and cooldowns end every day.
      </p>
    </div>
  )
}
