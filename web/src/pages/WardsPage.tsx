// For admins: the wards, and who is in each. Patients are moved on the patients page.
import React, { useState } from 'react'
import { Link } from 'react-router-dom'
import { Plus } from 'lucide-react'
import { api } from '../api/client'
import { errorMessage } from '../api/errors'
import { getToken } from '../api/session'
import { Button } from '../components/common/Button'
import { ErrorMessage } from '../components/common/ErrorMessage'
import { Field } from '../components/common/Field'
import { Layout } from '../components/common/Layout'
import { LoadingLine } from '../components/common/LoadingLine'
import { Modal } from '../components/common/Modal'
import { PageHeading } from '../components/common/PageHeading'
import { UserPicker, type PickedUser } from '../components/common/UserPicker'
import { useAuth } from '../hooks/useAuth'
import { useBlockClose } from '../hooks/useBlockClose'
import { useResource } from '../hooks/useResource'
import { useRun } from '../hooks/useRun'
import { useToast } from '../hooks/useToast'
import type { Ward } from '../types'

async function load() {
  const { items } = await api.listWards()
  return Promise.all(
    items.map(async (ward) => ({
      ward,
      people: await api.listUsers({ ward: ward.id, limit: 100 }),
    })),
  )
}

/** A form in a dialog with one write. */
const WriteForm: React.FC<{
  submitLabel: string
  ready: boolean
  write: () => Promise<string>
  children: React.ReactNode
}> = ({ submitLabel, ready, write, children }) => {
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  useBlockClose(busy)
  return (
    <form
      className="space-y-4"
      onSubmit={async (e) => {
        e.preventDefault()
        if (!ready || busy) return
        setBusy(true)
        setError('')
        const failure = await write()
        setError(failure)
        setBusy(false)
      }}
    >
      {children}
      <ErrorMessage message={error} />
      <Button type="submit" className="w-full" isLoading={busy} disabled={!ready}>
        {submitLabel}
      </Button>
    </form>
  )
}

const NewWard: React.FC<{ onDone: () => void }> = ({ onDone }) => {
  const [name, setName] = useState('')
  const { addToast } = useToast()
  return (
    <WriteForm
      submitLabel="Make the ward"
      ready={!!name.trim()}
      write={async () => {
        try {
          await api.createWard(name.trim())
        } catch (error) {
          return errorMessage(error)
        }
        addToast('Ward made', 'success')
        onDone()
        return ''
      }}
    >
      <Field label="Name of the ward">
        {(props) => (
          <input
            {...props}
            className="input-base"
            value={name}
            maxLength={100}
            required
            autoComplete="off"
            onChange={(e) => setName(e.target.value)}
          />
        )}
      </Field>
    </WriteForm>
  )
}

const AddPerson: React.FC<{ add: (id: string) => Promise<string> }> = ({ add }) => {
  const [person, setPerson] = useState<PickedUser | null>(null)
  return (
    <WriteForm submitLabel="Add to the ward" ready={!!person} write={() => add(person!.id)}>
      <p>Somebody who is in another ward is moved to this one.</p>
      <UserPicker label="Person" value={person} onChange={setPerson} />
    </WriteForm>
  )
}

export const WardsPage: React.FC = () => {
  const { user, login } = useAuth()
  const admin = user!.role === 'admin'
  const { data, error, isLoading, reload } = useResource(load)
  const { run, busy } = useRun(reload)
  const [dialog, setDialog] = useState<'new' | Ward | null>(null)
  const [failure, setFailure] = useState('')
  const close = () => setDialog(null)

  const setWard = async (userId: string, wardId: string | null, success: string) => {
    const failed = await run('ward', () => api.setUserWard(userId, wardId), success)
    // My own ward decides what I am offered.
    if (!failed && userId === user!.id) {
      const me = await api.me().catch(() => null)
      if (me) login(getToken()!, me)
    }
    return failed
  }

  if (!admin) {
    return (
      <Layout title="Wards">
        <PageHeading>Wards</PageHeading>
        <p className="mt-3">
          Only admins can change wards.{' '}
          <Link to="/" className="link">
            Back to home
          </Link>
        </p>
      </Layout>
    )
  }

  return (
    <Layout title="Wards">
      <div className="space-y-5">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <PageHeading>Wards</PageHeading>
          <Button onClick={() => setDialog('new')}>
            <Plus size={20} aria-hidden="true" /> New ward
          </Button>
        </div>
        <p>
          Patients are moved into and out of a ward on the{' '}
          <Link to="/patients" className="link">
            patients page
          </Link>
          .
        </p>
        <ErrorMessage message={error} quiet />
        <ErrorMessage message={failure} />
        {!data && !isLoading && (
          <Button variant="secondary" onClick={() => void reload()}>
            Try again
          </Button>
        )}
        <LoadingLine show={isLoading} />
        {data?.length === 0 && <p className="panel">No wards yet. Make one with "New ward".</p>}
        {data?.map(({ ward, people }) => (
          <section key={ward.id} aria-label={ward.name} className="max-w-2xl space-y-2">
            <h2 className="text-lg break-words">{ward.name}</h2>
            {people.items.length === 0 && <p className="text-muted">Nobody is in this ward.</p>}
            {people.items.length > 0 && (
              <ul className="rows">
                {people.items.map((person) => (
                  <li
                    key={person.id}
                    className="row flex flex-wrap items-center justify-between gap-3"
                  >
                    <span className="min-w-0 break-words">
                      {person.name}, {person.role}
                      <span className="block text-sm text-muted">{person.email}</span>
                    </span>
                    <Button
                      variant="secondary"
                      size="sm"
                      disabled={!!busy}
                      onClick={async () => {
                        setFailure('')
                        setFailure(
                          await setWard(person.id, null, `Removed from ${ward.name}`),
                        )
                      }}
                    >
                      Remove
                      <span className="sr-only">
                        {' '}
                        {person.name} from {ward.name}
                      </span>
                    </Button>
                  </li>
                ))}
              </ul>
            )}
            {people.total > people.items.length && (
              <p className="text-sm text-muted">
                Showing {people.items.length} of {people.total} people.
              </p>
            )}
            <Button variant="secondary" size="sm" onClick={() => setDialog(ward)}>
              Add a person<span className="sr-only"> to {ward.name}</span>
            </Button>
          </section>
        ))}
      </div>

      <Modal isOpen={dialog === 'new'} onClose={close} title="New ward">
        <NewWard
          onDone={() => {
            close()
            void reload()
          }}
        />
      </Modal>
      <Modal
        isOpen={dialog !== null && dialog !== 'new'}
        onClose={close}
        title={dialog && dialog !== 'new' ? `Add a person to ${dialog.name}` : 'Add a person'}
      >
        {dialog && dialog !== 'new' && (
          <AddPerson
            add={async (id) => {
              const failed = await setWard(id, dialog.id, `Added to ${dialog.name}`)
              if (!failed) close()
              return failed
            }}
          />
        )}
      </Modal>
    </Layout>
  )
}
