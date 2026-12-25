import React, { useCallback, useState } from 'react'
import { Plus } from 'lucide-react'
import { useSearchParams } from 'react-router-dom'
import { api } from '../api/client'
import { Button } from '../components/common/Button'
import { ErrorMessage } from '../components/common/ErrorMessage'
import { Field } from '../components/common/Field'
import { Layout } from '../components/common/Layout'
import { LoadingLine } from '../components/common/LoadingLine'
import { Modal } from '../components/common/Modal'
import { PageHeading } from '../components/common/PageHeading'
import { Pager } from '../components/common/Pager'
import { PatientForm } from '../components/patients/PatientForm'
import { WardForm } from '../components/patients/WardForm'
import { useAuth } from '../hooks/useAuth'
import { useDebounced } from '../hooks/useDebounced'
import { useNow } from '../hooks/useNow'
import { useResource } from '../hooks/useResource'
import type { Patient } from '../types'
import { MAX_SEARCH, pageAt, parseSearch } from '../utils/filters'
import { canCreateRecords } from '../utils/permissions'
import { ageText } from '../utils/time'

const PAGE_SIZE = 25

async function load(search: string, offset: number) {
  const q = search.trim() || undefined
  const page = await pageAt(
    (at) => api.listPatients({ q, limit: PAGE_SIZE, offset: at }),
    offset,
    PAGE_SIZE,
  )
  // "Nothing matches" and "No patients yet" need different words.
  const any = page.total > 0 || (!!q && (await api.listPatients({ limit: 1 })).total > 0)
  return { page, any }
}

const PatientRow: React.FC<{
  patient: Patient
  now: number
  /** For admins. */
  onWard?: () => void
}> = ({ patient, now, onWard }) => (
  <li className="row grid items-center gap-x-5 gap-y-1 break-words sm:grid-cols-[minmax(0,1.4fr)_6rem_minmax(0,1fr)_minmax(0,1fr)_minmax(0,1fr)_auto]">
    <h2 className="text-base">{patient.name}</h2>
    {patient.date_of_birth ? (
      <>
        <p>{ageText(patient.date_of_birth, now)}</p>
        {/* A date of birth has no time zone, so it is shown as sent. */}
        <p>Born {patient.date_of_birth.slice(0, 10)}</p>
      </>
    ) : (
      <p className="text-muted sm:col-span-2">Date of birth not recorded</p>
    )}
    <p>MRN {patient.mrn}</p>
    <p className={patient.ward_name ? '' : 'text-muted'}>{patient.ward_name ?? 'No ward'}</p>
    {onWard && (
      <Button variant="secondary" size="sm" className="justify-self-start" onClick={onWard}>
        Change ward<span className="sr-only"> of {patient.name}</span>
      </Button>
    )}
  </li>
)

export const PatientsPage: React.FC = () => {
  const [showForm, setShowForm] = useState(false)
  const [moving, setMoving] = useState<Patient | null>(null)
  const [offset, setOffset] = useState(0)
  const [params, setParams] = useSearchParams()
  const query = parseSearch(params.get('q'))
  // The box keeps its own text: the address changes a moment later, which would move the cursor.
  const [text, setText] = useState(query)
  const [seenQuery, setSeenQuery] = useState(query)
  if (query !== seenQuery) {
    // Also when the address changed from outside, such as by the "Patients" link.
    setSeenQuery(query)
    if (query !== text) {
      setText(query)
      setOffset(0)
    }
  }
  const { user } = useAuth()
  const now = useNow()
  const settled = useDebounced(text)
  const { data, error, isLoading, reload } = useResource(
    useCallback(() => load(settled, offset), [settled, offset]),
  )
  const mayCreate = !!user && canCreateRecords(user)

  const found = data?.page.items ?? []

  const search = (value: string) => {
    setText(value)
    setOffset(0)
    setParams(value ? { q: value } : {}, { replace: true })
  }

  return (
    <Layout title="Patients">
      <div className="space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <PageHeading>Patients</PageHeading>
          {mayCreate && (
            <Button onClick={() => setShowForm(true)}>
              <Plus size={20} aria-hidden="true" /> New patient
            </Button>
          )}
        </div>

        <div className="max-w-md">
          <Field label="Search by name or MRN">
            {(props) => (
              <input
                {...props}
                type="search"
                value={text}
                onChange={(e) => search(e.target.value)}
                maxLength={MAX_SEARCH}
                className="input-base"
                autoComplete="off"
              />
            )}
          </Field>
        </div>

        {/* Quiet: taking the focus would swallow what is being typed in the search. */}
        <ErrorMessage message={error} quiet />
        {error && !data && !isLoading && (
          <Button variant="secondary" onClick={() => void reload()}>
            Try again
          </Button>
        )}

        <LoadingLine show={isLoading} />
        {data && !isLoading && !data.any && (
          <p>
            No patients yet.{' '}
            {mayCreate
              ? 'Add one with "New patient".'
              : 'A doctor or an admin can add one, or an admin can add you to a ward.'}
          </p>
        )}
        <div role="status">
          {data && !isLoading && data.any && data.page.total === 0 && (
            <p>No patient matches this search. Check the name or MRN, or clear the search.</p>
          )}
        </div>
        {found.length > 0 && (
          <ul className={`rows ${isLoading ? 'opacity-50' : ''}`} inert={isLoading}>
            {found.map((patient) => (
              <PatientRow
                key={patient.id}
                patient={patient}
                now={now}
                onWard={user?.role === 'admin' ? () => setMoving(patient) : undefined}
              />
            ))}
          </ul>
        )}
        {data && (
          <Pager
            total={data.page.total}
            limit={PAGE_SIZE}
            offset={data.page.offset}
            onChange={setOffset}
          />
        )}
      </div>

      <Modal isOpen={showForm} onClose={() => setShowForm(false)} title="New patient">
        <PatientForm
          onSuccess={() => {
            setShowForm(false)
            void reload()
          }}
          onCancel={() => setShowForm(false)}
        />
      </Modal>
      <Modal isOpen={!!moving} onClose={() => setMoving(null)} title="Change ward">
        {moving && (
          <WardForm
            patient={moving}
            onDone={() => {
              setMoving(null)
              void reload()
            }}
          />
        )}
      </Modal>
    </Layout>
  )
}
