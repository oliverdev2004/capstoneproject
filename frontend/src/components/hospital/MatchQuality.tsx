// The matcher's score is a cost between 0 and 1 where LOWER is better:
//   0.5 × distance (as a share of 50 km) + 0.4 × blood-type penalty + 0.1 × recency penalty
// (backend/app/matching/cost.py). Shown the other way round, as a quality where higher is
// better, so it reads the same way as the rank. The raw score stays in the tooltip.
function matchQuality(score: number): number {
  return Math.round(Math.min(1, Math.max(0, 1 - score)) * 100)
}

export function MatchQuality({ score }: { score: number }) {
  const quality = matchQuality(score)
  return (
    <span
      className="inline-flex items-center gap-2"
      title={`Matcher score ${score.toFixed(3)} (lower is better)`}
    >
      <span className="h-1.5 w-16 overflow-hidden rounded-full bg-slate-200" aria-hidden="true">
        <span className="block h-full rounded-full bg-emerald-500" style={{ width: `${quality}%` }} />
      </span>
      <span className="tabular-nums">{quality}%</span>
    </span>
  )
}
