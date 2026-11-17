// A blood drop, drawn in the current text colour.
export function DropIcon({ className = 'h-5 w-5' }: { className?: string }) {
  return (
    <svg viewBox="0 0 24 24" className={className} fill="currentColor" aria-hidden="true">
      <path d="M12 2.5c-.3 0-.6.15-.78.4C9.4 5.4 5 11.4 5 15a7 7 0 0 0 14 0c0-3.6-4.4-9.6-6.22-12.1A.97.97 0 0 0 12 2.5Z" />
    </svg>
  )
}
