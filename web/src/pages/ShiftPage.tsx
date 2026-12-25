import React, { useCallback, useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import { api } from '../api/client'
import { Button } from '../components/common/Button'
import { ErrorMessage } from '../components/common/ErrorMessage'
import { Layout } from '../components/common/Layout'
import { Modal } from '../components/common/Modal'
import { PageHeading } from '../components/common/PageHeading'
import { LockedRow } from '../components/handoffs/HandoffRow'
import { AddPatients, CHECK_FIRST, EndShift, TakeOut } from '../components/shifts/ShiftDialogs'
import { ShiftHeadings, ShiftPatientRow } from '../components/shifts/ShiftPatientRow'
import { useAuth } from '../hooks/useAuth'
import { useNow } from '../hooks/useNow'
import { useReloadOnCheck } from '../hooks/useReloadOnCheck'
import { useResource } from '../hooks/useResource'
import { lockedChecks } from '../utils/home'
import { personName } from '../utils/people'
import { nextPatient, progressText, runningText } from '../utils/shift'
import { whenText } from '../utils/time'
import { buttonClass } from '../utils/ui'

type Dialog = 'add' | 'take-out' | 'end' | null

const BACK = { to: '/shifts', label: 'Shift handover' }

export const ShiftPage: React.FC = () => {
  const { id } = useParams<{ id: string }>()
  return <Shift key={id} id={id!} />
}

const Shift: React.FC<{ id: string }> = ({ id }) => {
  useReloadOnCheck()
  const { user } = useAuth()
  const now = useNow()
  const load = useCallback(() => api.getShiftSession(id), [id])
  const { data, error, isLoading, reload } = useResource(load, { refresh: true })
  const [dialog, setDialog] = useState<Dialog>(null)
  const close = () => setDialog(null)

  if (!data) {
    return (
      <Layout title="Shift handover" back={BACK} noPrint>
        {isLoading ? <p className="text-muted">Loading...</p> : <ErrorMessage message={error} />}
      </Layout>
    )
  }

  const sender = data.sender_id === user!.id
  const open = !data.ended_at
  const mayEnd = open && (sender || data.receiver_id === user!.id || user!.role === 'admin')
  const mayAdd = open && sender && user!.ward?.id === data.ward_id
  const mayTakeOut = open && sender && data.items.some((h) => h.status === 'DRAFT')
  const next = open ? nextPatient(data, user!.id) : null
  const locked = lockedChecks(data.locked)

  return (
    <Layout title="Shift handover" back={BACK} noPrint>
      <div className="space-y-5">
        <div>
          <PageHeading>Shift handover</PageHeading>
          <p className="break-words">
            From <strong>{personName(data.sender_name)}</strong> to{' '}
            <strong>{personName(data.receiver_name)}</strong>
            {data.ward_name && `, ${data.ward_name}`}
          </p>
          <p>
            <strong>{progressText(data)}</strong>
          </p>
          <p className="text-muted">
            {runningText(data, now)}
            {data.ended_at && `, ended ${whenText(data.ended_at, now)}`}
          </p>
        </div>

        <ErrorMessage message={error} quiet />

        {open && (
          <div className="flex flex-wrap gap-2">
            {next && (
              <Link to={`/handoffs/${next}`} className={buttonClass('primary')}>
                Next patient
              </Link>
            )}
            {mayAdd && (
              <Button variant="secondary" onClick={() => setDialog('add')}>
                Add patients
              </Button>
            )}
            {mayTakeOut && (
              <Button variant="secondary" onClick={() => setDialog('take-out')}>
                Take a patient out
              </Button>
            )}
            {mayEnd && (
              <Button
                variant={next ? 'secondary' : 'primary'}
                disabled={locked.length > 0}
                aria-describedby={locked.length > 0 ? 'end-check-first' : undefined}
                onClick={() => setDialog('end')}
              >
                End the shift handover
              </Button>
            )}
          </div>
        )}
        {mayEnd && locked.length > 0 && (
          <p id="end-check-first" className="text-muted">
            {CHECK_FIRST}
          </p>
        )}

        {locked.length > 0 && (
          <section aria-label="Continue your check">
            <h2 className="mb-2 text-lg">Continue your check</h2>
            <ul className="rows">
              {locked.map((entry) => (
                <LockedRow key={entry.check_id} entry={entry} />
              ))}
            </ul>
          </section>
        )}

        {data.items.length > 0 && (
          <section aria-label="Patients">
            <h2 className="mb-2 text-lg">Patients</h2>
            <ul className="rows">
              <ShiftHeadings />
              {data.items.map((handoff) => (
                <ShiftPatientRow key={handoff.id} handoff={handoff} user={user!} now={now} />
              ))}
            </ul>
          </section>
        )}

        {data.taken_out.length > 0 && (
          <section aria-label="Taken out">
            <h2 className="mb-1 text-lg">Taken out</h2>
            <ul>
              {data.taken_out.map((entry) => (
                <li key={entry.handoff_id} className="break-words">
                  {sender ? (
                    <Link
                      to={`/handoffs/${entry.handoff_id}`}
                      className="link inline-flex min-h-11 items-center lg:min-h-9"
                    >
                      {entry.patient_name ?? 'Unknown patient'}
                    </Link>
                  ) : (
                    (entry.patient_name ?? 'Unknown patient')
                  )}
                </li>
              ))}
            </ul>
          </section>
        )}
      </div>

      <Modal isOpen={dialog === 'add'} onClose={close} title="Add patients" size="lg">
        <AddPatients session={data} reload={reload} onClose={close} />
      </Modal>
      <Modal isOpen={dialog === 'take-out'} onClose={close} title="Take a patient out">
        <TakeOut session={data} reload={reload} onClose={close} />
      </Modal>
      <Modal isOpen={dialog === 'end'} onClose={close} title="End the shift handover" size="lg">
        <EndShift session={data} reload={reload} onClose={close} />
      </Modal>
    </Layout>
  )
}
