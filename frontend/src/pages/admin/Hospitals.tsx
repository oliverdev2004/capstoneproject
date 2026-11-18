import { useState } from 'react'

import { errorMessage } from '../../api/client'
import {
  Badge,
  Button,
  ConfirmDialog,
  Modal,
  Table,
  type BadgeTone,
  type Column,
} from '../../components/ui'
import {
  useAdminHospitals,
  useReactivateHospital,
  useSuspendHospital,
} from '../../hooks/useAdmin'
import type { AdminHospitalOut, HospitalStatus } from '../../types'
import { HospitalForm } from './HospitalForm'

const STATUS: Record<HospitalStatus, { label: string; tone: BadgeTone }> = {
  active: { label: 'Active', tone: 'success' },
  suspended: { label: 'Suspended', tone: 'danger' },
}

type Dialog =
  | { kind: 'add' }
  | { kind: 'edit'; hospital: AdminHospitalOut }
  | { kind: 'suspend'; hospital: AdminHospitalOut }
  | { kind: 'reactivate'; hospital: AdminHospitalOut }

// The super admin's list of hospitals: add, edit, suspend and reactivate them.
export function Hospitals() {
  const hospitals = useAdminHospitals()
  const suspend = useSuspendHospital()
  const reactivate = useReactivateHospital()
  const [dialog, setDialog] = useState<Dialog | null>(null)
  // The last hospital created, so its staff login can be shared.
  const [created, setCreated] = useState<AdminHospitalOut | null>(null)

  const open = (next: Dialog) => {
    suspend.reset()
    reactivate.reset()
    setDialog(next)
  }
  const close = () => setDialog(null)

  const columns: Column<AdminHospitalOut>[] = [
    {
      key: 'name',
      header: 'Hospital',
      className: 'min-w-40',
      cell: (h) => <span className="font-medium text-slate-900">{h.name}</span>,
    },
    { key: 'address', header: 'Address', className: 'min-w-48', cell: (h) => h.address },
    {
      key: 'phone',
      header: 'Staff login',
      className: 'whitespace-nowrap tabular-nums',
      cell: (h) => h.staff_phone,
    },
    {
      key: 'status',
      header: 'Status',
      cell: (h) => <Badge tone={STATUS[h.status].tone}>{STATUS[h.status].label}</Badge>,
    },
    {
      key: 'patients',
      header: 'Patients',
      className: 'text-right tabular-nums',
      cell: (h) => h.patient_count,
    },
    {
      key: 'open',
      header: 'Open requests',
      className: 'text-right tabular-nums',
      cell: (h) => h.open_request_count,
    },
    {
      key: 'actions',
      header: <span className="sr-only">Actions</span>,
      cell: (h) => (
        <div className="flex justify-end gap-2 whitespace-nowrap">
          <Button size="sm" variant="secondary" onClick={() => open({ kind: 'edit', hospital: h })}>
            Edit
          </Button>
          {h.status === 'active' ? (
            <Button size="sm" variant="danger" onClick={() => open({ kind: 'suspend', hospital: h })}>
              Suspend
            </Button>
          ) : (
            <Button size="sm" variant="secondary" onClick={() => open({ kind: 'reactivate', hospital: h })}>
              Reactivate
            </Button>
          )}
        </div>
      ),
    },
  ]

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-semibold">Hospitals</h1>
          {hospitals.data && hospitals.data.length > 0 && (
            <p className="text-sm text-slate-500">
              {hospitals.data.length} {hospitals.data.length === 1 ? 'hospital' : 'hospitals'},{' '}
              {hospitals.data.filter((h) => h.status === 'suspended').length} suspended
            </p>
          )}
        </div>
        <Button
          onClick={() => {
            setCreated(null)
            open({ kind: 'add' })
          }}
        >
          Add hospital
        </Button>
      </div>

      {created && (
        <div
          role="status"
          className="flex flex-wrap items-start justify-between gap-3 rounded-lg border border-emerald-200 bg-emerald-50 p-4 text-emerald-900"
        >
          <p>
            <span className="font-medium">{created.name}</span> was created. Its staff log in with
            phone <span className="font-semibold tabular-nums">{created.staff_phone}</span> and the
            initial password you chose.
          </p>
          <Button size="sm" variant="ghost" onClick={() => setCreated(null)}>
            Dismiss
          </Button>
        </div>
      )}

      {hospitals.isError ? (
        <div className="space-y-3">
          <p role="alert" className="text-brand-700">
            {errorMessage(hospitals.error, 'Could not load the hospitals')}
          </p>
          <Button variant="secondary" onClick={() => void hospitals.refetch()}>
            Try again
          </Button>
        </div>
      ) : (
        <Table
          caption="Hospitals"
          columns={columns}
          rows={hospitals.data}
          rowKey={(h) => h.id}
          loading={hospitals.isPending}
          emptyMessage={
            <>
              <span className="block font-medium text-slate-700">No hospitals yet</span>
              Add a hospital to give its staff a login.
            </>
          }
        />
      )}

      <Modal
        open={dialog?.kind === 'add' || dialog?.kind === 'edit'}
        onClose={close}
        title={dialog?.kind === 'edit' ? 'Edit hospital' : 'Add hospital'}
      >
        {dialog?.kind === 'edit' && <HospitalForm hospital={dialog.hospital} onDone={close} />}
        {dialog?.kind === 'add' && <HospitalForm onDone={close} onCreated={setCreated} />}
      </Modal>

      <ConfirmDialog
        open={dialog?.kind === 'suspend'}
        title="Suspend this hospital?"
        confirmLabel="Suspend hospital"
        loading={suspend.isPending}
        error={suspend.isError ? errorMessage(suspend.error, 'Could not suspend the hospital') : undefined}
        onClose={close}
        onConfirm={() => {
          if (dialog?.kind === 'suspend') suspend.mutate(dialog.hospital.id, { onSuccess: close })
        }}
      >
        {dialog?.kind === 'suspend' && (
          <div className="space-y-2">
            <p>
              <span className="font-medium">{dialog.hospital.name}</span> will be suspended:
            </p>
            <ul className="list-disc space-y-1 pl-5">
              <li>Its staff can no longer log in.</li>
              <li>
                Anyone signed in now is logged out the next time their page contacts the server.
              </li>
              <li>Its patients, requests and matched donors are kept.</li>
              <li>Matching skips its open requests until it is reactivated.</li>
            </ul>
          </div>
        )}
      </ConfirmDialog>

      <ConfirmDialog
        open={dialog?.kind === 'reactivate'}
        title="Reactivate this hospital?"
        confirmLabel="Reactivate hospital"
        confirmVariant="primary"
        loading={reactivate.isPending}
        error={
          reactivate.isError
            ? errorMessage(reactivate.error, 'Could not reactivate the hospital')
            : undefined
        }
        onClose={close}
        onConfirm={() => {
          if (dialog?.kind === 'reactivate') reactivate.mutate(dialog.hospital.id, { onSuccess: close })
        }}
      >
        {dialog?.kind === 'reactivate' && (
          <p>
            The staff of <span className="font-medium">{dialog.hospital.name}</span> can log in
            again with their existing password, and its open requests are included in matching
            again.
          </p>
        )}
      </ConfirmDialog>
    </div>
  )
}
