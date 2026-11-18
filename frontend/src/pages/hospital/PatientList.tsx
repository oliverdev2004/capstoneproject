import { isAxiosError } from 'axios'
import { useMemo, useState } from 'react'
import { Link, useLocation, useNavigate } from 'react-router-dom'

import { errorMessage } from '../../api/client'
import { RequestForm } from '../../components/hospital/RequestForm'
import { RequiredBy } from '../../components/hospital/RequiredBy'
import {
  Button,
  ConfirmDialog,
  Modal,
  RequestStatusBadge,
  Table,
  UrgencyBadge,
  type Column,
} from '../../components/ui'
import { useCancelRequest, useDeletePatient, usePatients, useRequests } from '../../hooks/useHospital'
import type { PatientOut, RequestOut } from '../../types'
import { PatientForm } from './PatientForm'

// Which dialog is open, and for what.
type Dialog =
  | { kind: 'add' }
  | { kind: 'edit'; patient: PatientOut }
  | { kind: 'request'; patient: PatientOut }
  | { kind: 'delete'; patient: PatientOut }
  | { kind: 'cancel'; request: RequestOut; patient: PatientOut }

// The hospital's patients, each with their blood requests.
export function PatientList() {
  const patients = usePatients()
  const requests = useRequests()
  const deletePatient = useDeletePatient()
  const cancelRequest = useCancelRequest()
  const location = useLocation()
  const navigate = useNavigate()
  // The dashboard's "Add patient" links here with { addPatient: true } to open the form.
  const [dialog, setDialog] = useState<Dialog | null>(() =>
    (location.state as { addPatient?: boolean } | null)?.addPatient ? { kind: 'add' } : null,
  )

  // Requests grouped by patient, newest first (the order the API returns them in).
  const requestsByPatient = useMemo(() => {
    const groups = new Map<string, RequestOut[]>()
    for (const request of requests.data ?? []) {
      const list = groups.get(request.patient_id) ?? []
      list.push(request)
      groups.set(request.patient_id, list)
    }
    return groups
  }, [requests.data])

  const open = (next: Dialog) => {
    deletePatient.reset()
    cancelRequest.reset()
    setDialog(next)
  }
  const close = () => {
    setDialog(null)
    // Forget the dashboard's request, so a reload or Back does not open the form again.
    if (location.state) navigate(location.pathname, { replace: true, state: null })
  }

  const columns: Column<PatientOut>[] = [
    {
      key: 'name',
      header: 'Patient',
      className: 'min-w-40',
      cell: (patient) => (
        <div>
          <p className="font-medium text-slate-900">{patient.full_name}</p>
          {patient.notes && <p className="mt-0.5 line-clamp-2 text-slate-500">{patient.notes}</p>}
        </div>
      ),
    },
    {
      key: 'blood',
      header: 'Blood type',
      className: 'whitespace-nowrap',
      cell: (patient) => (
        <span className="rounded bg-brand-100 px-2 py-0.5 font-semibold text-brand-700">
          {patient.blood_type}
        </span>
      ),
    },
    {
      key: 'requests',
      header: 'Requests',
      className: 'min-w-72',
      cell: (patient) => (
        <PatientRequests
          requests={requestsByPatient.get(patient.id) ?? []}
          loading={requests.isPending}
          failed={requests.isError}
          onCancel={(request) => open({ kind: 'cancel', request, patient })}
        />
      ),
    },
    {
      key: 'actions',
      header: <span className="sr-only">Actions</span>,
      cell: (patient) => (
        <div className="flex justify-end gap-2 whitespace-nowrap">
          <Button size="sm" variant="secondary" onClick={() => open({ kind: 'edit', patient })}>
            Edit
          </Button>
          <Button size="sm" variant="secondary" onClick={() => open({ kind: 'request', patient })}>
            New request
          </Button>
          <Button size="sm" variant="danger" onClick={() => open({ kind: 'delete', patient })}>
            Delete
          </Button>
        </div>
      ),
    },
  ]

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-semibold">Patients</h1>
          {patients.data && patients.data.length > 0 && (
            <p className="text-sm text-slate-500">
              {patients.data.length} {patients.data.length === 1 ? 'patient' : 'patients'}
            </p>
          )}
        </div>
        <Button onClick={() => open({ kind: 'add' })}>Add patient</Button>
      </div>

      {patients.isError ? (
        <div className="space-y-3">
          <p role="alert" className="text-brand-700">
            {errorMessage(patients.error, 'Could not load the patients')}
          </p>
          <Button variant="secondary" onClick={() => void patients.refetch()}>
            Try again
          </Button>
        </div>
      ) : (
        <Table
          caption="Patients"
          columns={columns}
          rows={patients.data}
          rowKey={(patient) => patient.id}
          loading={patients.isPending}
          emptyMessage={
            <>
              <span className="block font-medium text-slate-700">No patients yet</span>
              Add a patient to create blood requests for them.
            </>
          }
        />
      )}

      <Modal
        open={dialog?.kind === 'add' || dialog?.kind === 'edit'}
        onClose={close}
        title={dialog?.kind === 'edit' ? 'Edit patient' : 'Add patient'}
      >
        {dialog?.kind === 'edit' && <PatientForm patient={dialog.patient} onDone={close} />}
        {dialog?.kind === 'add' && <PatientForm onDone={close} />}
      </Modal>

      <Modal open={dialog?.kind === 'request'} onClose={close} title="New blood request">
        {dialog?.kind === 'request' && <RequestForm patient={dialog.patient} onDone={close} />}
      </Modal>

      <ConfirmDialog
        open={dialog?.kind === 'delete'}
        title="Delete patient?"
        confirmLabel="Delete patient"
        loading={deletePatient.isPending}
        error={deletePatient.isError ? deleteErrorMessage(deletePatient.error) : undefined}
        onClose={close}
        onConfirm={() => {
          if (dialog?.kind === 'delete') deletePatient.mutate(dialog.patient.id, { onSuccess: close })
        }}
      >
        {dialog?.kind === 'delete' && (
          <p>
            <span className="font-medium">{dialog.patient.full_name}</span> will be deleted together
            with {requestCountText(requestsByPatient.get(dialog.patient.id)?.length ?? 0)} and the
            donors suggested for them. This cannot be undone.
          </p>
        )}
      </ConfirmDialog>

      <ConfirmDialog
        open={dialog?.kind === 'cancel'}
        title="Cancel this request?"
        confirmLabel="Cancel request"
        loading={cancelRequest.isPending}
        error={
          cancelRequest.isError
            ? errorMessage(cancelRequest.error, 'Could not cancel the request')
            : undefined
        }
        onClose={close}
        onConfirm={() => {
          if (dialog?.kind === 'cancel') cancelRequest.mutate(dialog.request.id, { onSuccess: close })
        }}
      >
        {dialog?.kind === 'cancel' && (
          <p>
            The {dialog.request.units}-unit request for{' '}
            <span className="font-medium">{dialog.patient.full_name}</span> will be closed. Its
            suggested donors are removed; donors already contacted or who donated stay in the
            history.
          </p>
        )}
      </ConfirmDialog>
    </div>
  )
}

function PatientRequests({
  requests,
  loading,
  failed,
  onCancel,
}: {
  requests: RequestOut[]
  loading: boolean
  failed: boolean
  onCancel: (request: RequestOut) => void
}) {
  if (loading) return <span className="text-slate-500">Loading…</span>
  if (failed) return <span className="text-brand-700">Could not load requests</span>
  if (requests.length === 0) return <span className="text-slate-500">No requests</span>

  return (
    <ul className="space-y-2">
      {requests.map((request) => (
        <li key={request.id} className="flex flex-wrap items-center gap-x-2 gap-y-1">
          <UrgencyBadge urgency={request.urgency} />
          <span className="text-slate-700">
            {request.units} {request.units === 1 ? 'unit' : 'units'}
          </span>
          <RequestStatusBadge status={request.status} />
          {request.required_by && (
            <RequiredBy date={request.required_by} open={request.status === 'open'} />
          )}
          <Link
            to={`/hospital/requests/${request.id}`}
            className="font-medium text-brand-700 hover:underline"
          >
            View
          </Link>
          {request.status === 'open' && (
            <Button size="sm" variant="ghost" onClick={() => onCancel(request)}>
              Cancel
            </Button>
          )}
        </li>
      ))}
    </ul>
  )
}

function requestCountText(count: number): string {
  if (count === 0) return 'no requests'
  return count === 1 ? 'its 1 request' : `its ${count} requests`
}

// The API refuses (409) to delete a patient whose history must be kept. Explain what
// the hospital can do about it, with the API's own message underneath.
function deleteErrorMessage(error: unknown) {
  const detail = errorMessage(error, 'Could not delete the patient')
  if (!isAxiosError(error) || error.response?.status !== 409) return detail
  return (
    <>
      <p className="font-medium">This patient cannot be deleted.</p>
      <p className="mt-1">
        A donor has already donated for them, or a donor is marked as contacted on an open
        request. Donations are kept as a record. If a request is still open, mark its contacted
        donors as donated or declined, or cancel the request, and then try again.
      </p>
      <p className="mt-1 text-brand-700/80">Server: {detail}</p>
    </>
  )
}
