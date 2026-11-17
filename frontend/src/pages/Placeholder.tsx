// Stands in for a role's pages until they are built: donor pages later in Phase 3,
// hospital pages on Oliver's branch, admin pages in Phase 4.
export function Placeholder({ title }: { title: string }) {
  return (
    <section className="rounded-lg border border-dashed border-slate-300 bg-white p-8 text-center">
      <h1 className="text-xl font-semibold">{title}</h1>
      <p className="mt-2 text-slate-500">You are signed in. This area is still being built.</p>
    </section>
  )
}
