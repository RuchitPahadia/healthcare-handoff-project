// Adding a patient late, taking a draft out, and ending a shift handover.
import React, { useCallback, useEffect, useRef, useState } from 'react'
import { api } from '../../api/client'
import { errorCode, errorMessage, isVersionConflict, namedIds } from '../../api/errors'
import { useBlockClose } from '../../hooks/useBlockClose'
import { useResource } from '../../hooks/useResource'
import { useToast } from '../../hooks/useToast'
import type { ShiftSessionPage } from '../../types'
import { personName } from '../../utils/people'
import { leftText, leftToDo, MAX_PATIENTS, patientText } from '../../utils/shift'
import { Button } from '../common/Button'
import { ErrorMessage } from '../common/ErrorMessage'
import { Field } from '../common/Field'
import { PatientPicker } from './PatientPicker'

export const CHECK_FIRST = 'Finish your open check before ending the shift handover.'

const CHANGED =
  'The shift handover changed. It has been reloaded: check it, then try again.'

interface Props {
  session: ShiftSessionPage
  reload: () => Promise<unknown>
  onClose: () => void
}

/** One write from a dialog: close and say so, or show why not. */
function useWrite(reload: () => Promise<unknown>, onClose: () => void) {
  const { addToast } = useToast()
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  useBlockClose(busy)

  const write = async (
    request: () => Promise<unknown>,
    success: string,
    refused?: (failure: unknown) => Promise<boolean>,
  ) => {
    if (busy) return
    setBusy(true)
    setError('')
    try {
      await request()
      addToast(success, 'success')
      await reload()
      setBusy(false)
      onClose()
    } catch (failure) {
      await reload()
      if (!(await refused?.(failure))) {
        setError(isVersionConflict(failure) ? CHANGED : errorMessage(failure))
      }
      setBusy(false)
    }
  }

  return { write, busy, error }
}

export const AddPatients: React.FC<Props> = ({ session, reload, onClose }) => {
  const [chosen, setChosen] = useState(() => new Set<string>())
  const { write, busy, error } = useWrite(reload, onClose)
  return (
    <form
      className="space-y-4"
      onSubmit={(e) => {
        e.preventDefault()
        void write(
          () => api.addToShift(session.id, [...chosen], session.version),
          'Added to the shift handover',
        )
      }}
    >
      <PatientPicker chosen={chosen} onChange={setChosen} />
      <ErrorMessage message={error} />
      <Button
        type="submit"
        className="w-full"
        isLoading={busy}
        disabled={!chosen.size || chosen.size > MAX_PATIENTS}
      >
        Add to the shift handover
      </Button>
    </form>
  )
}

export const TakeOut: React.FC<Props> = ({ session, reload, onClose }) => {
  const [id, setId] = useState('')
  const { write, busy, error } = useWrite(reload, onClose)
  return (
    <form
      className="space-y-4"
      onSubmit={(e) => {
        e.preventDefault()
        void write(
          () => api.takeOutOfShift(session.id, id, session.version),
          'Taken out of the shift handover',
        )
      }}
    >
      <p>
        The draft stays an ordinary draft, and you stay responsible for the patient. Only a draft
        can be taken out.
      </p>
      <Field label="Patient to take out">
        {(props) => (
          <select
            {...props}
            className="input-base"
            required
            value={id}
            onChange={(e) => setId(e.target.value)}
          >
            <option value="">Select a patient</option>
            {session.items
              .filter((h) => h.status === 'DRAFT')
              .map((h) => (
                <option key={h.id} value={h.id}>
                  {patientText(h)}
                </option>
              ))}
          </select>
        )}
      </Field>
      <ErrorMessage message={error} />
      <Button type="submit" className="w-full" isLoading={busy} disabled={!id}>
        Take out
      </Button>
    </form>
  )
}

export const EndShift: React.FC<Props> = ({ session, reload, onClose }) => {
  // Read afresh: who is responsible has to be true at the moment of ending.
  const load = useCallback(() => api.getShiftSession(session.id), [session.id])
  const fresh = useResource(load)
  const [left, setLeft] = useState<ReturnType<typeof leftToDo>>([])
  const { write, busy, error } = useWrite(reload, onClose)
  const data = fresh.data
  const checking = !!data?.locked.length
  // Above the list, and brought into view: the button that was pressed is below it.
  const refusal = useRef<HTMLDivElement>(null)
  useEffect(() => {
    if (!left.length) return
    refusal.current?.focus({ preventScroll: true })
    // Its top: the list of those left can be taller than the dialog.
    refusal.current?.scrollIntoView({ block: 'start' })
  }, [left])

  const refused = async (failure: unknown) => {
    await fresh.reload()
    if (errorCode(failure) !== 'SESSION_NOT_FINISHED') return false
    const now = await load().catch(() => data!)
    setLeft(leftToDo(now.items, namedIds(failure, 'handoff_ids')))
    return true
  }

  const end = () => {
    setLeft([])
    void write(() => api.endShift(session.id, data!.version), 'Shift handover ended', refused)
  }

  return (
    <div className="space-y-4">
      {left.length > 0 && (
        <div ref={refusal} tabIndex={-1} role="alert" className="space-y-1">
          <p className="font-semibold">
            The shift handover cannot end yet. {leftText(left.length)}
          </p>
          <ul>
            {left.map((entry) => (
              <li key={entry.id} className="break-words">
                {entry.name}: {entry.need}
              </li>
            ))}
          </ul>
        </div>
      )}
      <ErrorMessage message={error} />
      {checking && (
        <p id="end-dialog-check-first" className="font-semibold">
          {CHECK_FIRST}
        </p>
      )}
      <ErrorMessage message={fresh.error} />
      {!data && !fresh.error && <p className="text-muted">Loading...</p>}
      {data && (
        <>
          <p>Who is responsible for each patient now:</p>
          <ul className="rows">
            {data.locked.map((entry) => (
              <li key={entry.id} className="px-4 py-2 break-words">
                {entry.patient_name ?? 'A patient'}: hidden while your check is open
              </li>
            ))}
            {data.items.map((h) => (
              <li key={h.id} className="px-4 py-2 break-words">
                {patientText(h)}:{' '}
                <strong>{personName(h.responsible_name)}</strong>
              </li>
            ))}
          </ul>
        </>
      )}
      <Button
        className="w-full"
        isLoading={busy}
        disabled={!data || checking}
        aria-describedby={checking ? 'end-dialog-check-first' : undefined}
        onClick={end}
      >
        End the shift handover
      </Button>
    </div>
  )
}
