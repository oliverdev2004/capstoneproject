import type { ReactNode } from 'react'

import { alertClass } from '../../lib/formStyles'
import { Button } from './Button'
import { Modal } from './Modal'

interface ConfirmDialogProps {
  open: boolean
  title: ReactNode
  // What will happen, in a sentence or two.
  children: ReactNode
  confirmLabel: string
  onConfirm: () => void
  onClose: () => void
  // True while the action runs: disables both buttons.
  loading?: boolean
  // Shown instead of the description when the action failed, e.g. the API's 409 message.
  error?: ReactNode
}

// Asks before a destructive action. Used instead of window.confirm.
export function ConfirmDialog({
  open,
  title,
  children,
  confirmLabel,
  onConfirm,
  onClose,
  loading = false,
  error,
}: ConfirmDialogProps) {
  return (
    <Modal open={open} onClose={loading ? () => {} : onClose} title={title}>
      <div className="space-y-4">
        {/* Once the action has failed, the description of what it would do no longer applies. */}
        {!error && <div className="text-slate-700">{children}</div>}
        {error && (
          <div role="alert" className={alertClass}>
            {error}
          </div>
        )}
        <div className="flex justify-end gap-2">
          <Button variant="secondary" onClick={onClose} disabled={loading}>
            {error ? 'Close' : 'Keep it'}
          </Button>
          {!error && (
            <Button variant="danger" onClick={onConfirm} loading={loading}>
              {confirmLabel}
            </Button>
          )}
        </div>
      </div>
    </Modal>
  )
}
