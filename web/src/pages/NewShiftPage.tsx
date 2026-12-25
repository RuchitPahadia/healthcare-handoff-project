import React, { useEffect, useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { api } from '../api/client'
import { errorMessage, namedIds } from '../api/errors'
import { Button } from '../components/common/Button'
import { ErrorMessage } from '../components/common/ErrorMessage'
import { Layout } from '../components/common/Layout'
import { PageHeading } from '../components/common/PageHeading'
import { UserPicker, type PickedUser } from '../components/common/UserPicker'
import { PatientPicker } from '../components/shifts/PatientPicker'
import { useAuth } from '../hooks/useAuth'
import { useToast } from '../hooks/useToast'
import { canStartShift } from '../utils/permissions'
import { MAX_PATIENTS } from '../utils/shift'

/** The open shift handover of mine that has one of these patients, else null. */
async function sessionWith(patientIds: string[]): Promise<string | null> {
  for (let offset = 0; ; offset += 100) {
    const { items, total } = await api.shiftCandidates({ limit: 100, offset })
    const found = items.find((p) => p.session_id && patientIds.includes(p.id))
    if (found) return found.session_id
    if (offset + 100 >= total) return null
  }
}

/** The patients I hold, to be ticked at the start. The server lists them first. */
async function held(): Promise<string[]> {
  const ids: string[] = []
  for (let offset = 0; ids.length < MAX_PATIENTS; offset += 100) {
    const { items, total } = await api.shiftCandidates({ limit: 100, offset })
    for (const p of items) if (p.held && !p.session_id) ids.push(p.id)
    if (!items.at(-1)?.held || offset + 100 >= total) break
  }
  return ids.slice(0, MAX_PATIENTS)
}

const NewShift: React.FC<{ userId: string; ward: { id: string; name: string } }> = ({
  userId,
  ward,
}) => {
  const navigate = useNavigate()
  const { addToast } = useToast()
  const [receiver, setReceiver] = useState<PickedUser | null>(null)
  const [chosen, setChosen] = useState(() => new Set<string>())
  const [ticking, setTicking] = useState(true)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [elsewhere, setElsewhere] = useState<{ count: number; session: string | null } | null>(null)

  // Once: a search or a second look never ticks anything again.
  useEffect(() => {
    let on = true
    held().then(
      (ids) => {
        if (!on) return
        setChosen((before) => new Set([...before, ...ids]))
        setTicking(false)
      },
      (failure) => {
        if (!on) return
        setError(errorMessage(failure))
        setTicking(false)
      },
    )
    return () => {
      on = false
    }
  }, [])

  const blocked = !receiver
    ? 'Choose who takes over.'
    : !chosen.size
      ? 'Tick at least one patient.'
      : chosen.size > MAX_PATIENTS
        ? `Choose at most ${MAX_PATIENTS} patients.`
        : ''

  const start = async (e: React.FormEvent) => {
    e.preventDefault()
    if (blocked || busy || ticking) return
    setBusy(true)
    setError('')
    setElsewhere(null)
    try {
      const session = await api.startShift(receiver!.id, [...chosen])
      addToast('Shift handover started', 'success')
      navigate(`/shifts/${session.id}`, { replace: true })
    } catch (failure) {
      // Those already in another open handover of mine are unticked.
      const taken = namedIds(failure, 'patient_ids')
      if (taken.length) {
        setChosen(new Set([...chosen].filter((id) => !taken.includes(id))))
      }
      if (taken.length) {
        const session = await sessionWith(taken).catch(() => null)
        setElsewhere({ count: taken.length, session })
      }
      setError(errorMessage(failure))
      setBusy(false)
    }
  }

  return (
    <form onSubmit={start} className="panel max-w-2xl space-y-5">
      <p className="text-muted">
        {ward.name}. Each patient gets an empty draft of their own. Nothing is copied from an
        earlier handoff.
      </p>
      <UserPicker
        label="Receiver"
        value={receiver}
        onChange={setReceiver}
        excludeId={userId}
        ward={ward.id}
      />
      <PatientPicker chosen={chosen} onChange={setChosen} />
      <ErrorMessage message={error}>
        {elsewhere && (
          <p>
            {elsewhere.count} of those ticked are in{' '}
            {elsewhere.session ? (
              <Link
                to={`/shifts/${elsewhere.session}`}
                className="link inline-flex min-h-11 items-center"
              >
                another open shift handover
              </Link>
            ) : (
              'another open shift handover'
            )}{' '}
            and are unticked now.
          </p>
        )}
      </ErrorMessage>
      {blocked && (
        <p id="start-blocked" className="text-muted">
          {blocked}
        </p>
      )}
      <Button
        type="submit"
        isLoading={busy}
        disabled={!!blocked || ticking}
        aria-describedby={blocked ? 'start-blocked' : undefined}
      >
        Start the shift handover
      </Button>
    </form>
  )
}

export const NewShiftPage: React.FC = () => {
  const { user } = useAuth()
  return (
    <Layout title="New shift handover" back={{ to: '/shifts', label: 'Shift handover' }}>
      <div className="space-y-5">
        <PageHeading>New shift handover</PageHeading>
        {canStartShift(user!) ? (
          <NewShift userId={user!.id} ward={user!.ward!} />
        ) : (
          <p>You are not in a ward. An admin can add you to one.</p>
        )}
      </div>
    </Layout>
  )
}
