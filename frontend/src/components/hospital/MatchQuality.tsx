// Turns the matcher's cost (0-1, lower is better) into a quality where higher is better.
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
