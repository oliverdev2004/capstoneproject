import type { ReactNode } from 'react'

import { Spinner } from './Spinner'

export interface Column<T> {
  // Unique within the table; used as the React key.
  key: string
  header: ReactNode
  cell: (row: T) => ReactNode
  className?: string
}

interface TableProps<T> {
  columns: Column<T>[]
  rows: T[] | undefined
  rowKey: (row: T) => string
  loading?: boolean
  emptyMessage?: ReactNode
  // Describes the table for screen readers.
  caption?: string
}

// A plain data table. While `loading` it shows a spinner; with no rows it shows
// `emptyMessage`.
export function Table<T>({
  columns,
  rows,
  rowKey,
  loading = false,
  emptyMessage = 'Nothing to show yet.',
  caption,
}: TableProps<T>) {
  let body: ReactNode
  if (loading) {
    body = (
      <FullWidthRow span={columns.length}>
        <span className="inline-flex items-center gap-2" role="status">
          <Spinner /> Loading…
        </span>
      </FullWidthRow>
    )
  } else if (!rows || rows.length === 0) {
    body = <FullWidthRow span={columns.length}>{emptyMessage}</FullWidthRow>
  } else {
    body = rows.map((row) => (
      <tr key={rowKey(row)} className="hover:bg-slate-50">
        {columns.map((column) => (
          <td key={column.key} className={`px-4 py-3 align-middle ${column.className ?? ''}`}>
            {column.cell(row)}
          </td>
        ))}
      </tr>
    ))
  }

  return (
    <div className="overflow-x-auto rounded-lg border border-slate-200 bg-white">
      <table className="w-full text-left text-sm">
        {caption && <caption className="sr-only">{caption}</caption>}
        <thead className="border-b border-slate-200 bg-slate-50 text-slate-600">
          <tr>
            {columns.map((column) => (
              <th
                key={column.key}
                scope="col"
                className={`px-4 py-2.5 font-medium ${column.className ?? ''}`}
              >
                {column.header}
              </th>
            ))}
          </tr>
        </thead>
        <tbody className="divide-y divide-slate-200">{body}</tbody>
      </table>
    </div>
  )
}

function FullWidthRow({ span, children }: { span: number; children: ReactNode }) {
  return (
    <tr>
      <td colSpan={span} className="px-4 py-8 text-center text-slate-500">
        {children}
      </td>
    </tr>
  )
}
