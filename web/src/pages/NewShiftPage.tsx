import React, { useEffect, useState } from 'react'
import { useNavigate } from 'react-router-dom'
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
      const unticked = taken.length
        ? `\n${taken.length} of those ticked are in another open shift handover and are unticked now.`
        : ''
      setError(errorMessage(failure) + unticked)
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
      <ErrorMessage message={error} />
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
