import React, { useState } from 'react'
import { Plus } from 'lucide-react'
import { useSearchParams } from 'react-router-dom'
import { allPatients } from '../api/lists'
import { Button } from '../components/common/Button'
import { ErrorMessage } from '../components/common/ErrorMessage'
import { Field } from '../components/common/Field'
import { Layout } from '../components/common/Layout'
import { Modal } from '../components/common/Modal'
import { PageHeading } from '../components/common/PageHeading'
import { Pager } from '../components/common/Pager'
import { PatientForm } from '../components/patients/PatientForm'
import { useAuth } from '../hooks/useAuth'
import { useNow } from '../hooks/useNow'
import { useResource } from '../hooks/useResource'
import type { Patient } from '../types'
import { matchPatients } from '../utils/patients'
import { canCreateRecords } from '../utils/permissions'
import { ageText } from '../utils/time'

const PAGE_SIZE = 25

const PatientRow: React.FC<{ patient: Patient; now: number }> = ({ patient, now }) => (
  <li className="row grid items-center gap-x-5 gap-y-1 break-words sm:grid-cols-[minmax(0,1.4fr)_6rem_minmax(0,1fr)_minmax(0,1fr)]">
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
  </li>
)

export const PatientsPage: React.FC = () => {
  const [showForm, setShowForm] = useState(false)
  const [offset, setOffset] = useState(0)
  const [params, setParams] = useSearchParams()
  const query = params.get('q') ?? ''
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
  const { data, error, isLoading, reload } = useResource(allPatients)
  const mayCreate = !!user && canCreateRecords(user)

  const found = matchPatients(data?.items ?? [], text)
  const lastPage = Math.max(0, Math.ceil(found.length / PAGE_SIZE) - 1) * PAGE_SIZE
  const start = Math.min(offset, lastPage)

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
                className="input-base"
                autoComplete="off"
              />
            )}
          </Field>
        </div>

        <ErrorMessage message={error} />
        {error && !data && !isLoading && (
          <Button variant="secondary" onClick={() => void reload()}>
            Try again
          </Button>
        )}

        {isLoading && <p>Loading patients...</p>}
        {data && data.items.length === 0 && (
          <p>
            No patients yet.{' '}
            {mayCreate ? 'Add one with "New patient".' : 'A doctor or an admin can add one.'}
          </p>
        )}
        <div role="status">
          {data && data.items.length > 0 && found.length === 0 && (
            <p>No patient matches this search. Check the name or MRN, or clear the search.</p>
          )}
        </div>
        {data && !data.complete && (
          <p className="text-sm text-muted">
            Only {data.items.length} patients are loaded, so the search covers only those.
          </p>
        )}
        {found.length > 0 && (
          <ul className="rows">
            {found.slice(start, start + PAGE_SIZE).map((patient) => (
              <PatientRow key={patient.id} patient={patient} now={now} />
            ))}
          </ul>
        )}
        <Pager total={found.length} limit={PAGE_SIZE} offset={start} onChange={setOffset} />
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
    </Layout>
  )
}
