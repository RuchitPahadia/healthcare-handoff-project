// A new handoff: only what the server requires. The rest is written on the draft.
import React, { useCallback, useId, useState } from 'react'
import { api } from '../../api/client'
import { errorMessage } from '../../api/errors'
import { useAuth } from '../../hooks/useAuth'
import { useDebounced } from '../../hooks/useDebounced'
import { useResource } from '../../hooks/useResource'
import type { Patient, Priority, Severity as SeverityValue, User } from '../../types'
import { MAX_SEARCH } from '../../utils/filters'
import {
  fromLocalInput,
  INVALID_DATE_MESSAGE,
  isValidLocalInput,
  MAX_LOCAL_INPUT,
  PRIORITY_LABELS,
  SEVERITY_LABELS,
} from '../../utils/format'
import { ownWardOnly } from '../../utils/permissions'
import { Button } from '../common/Button'
import { ErrorMessage } from '../common/ErrorMessage'
import { Field } from '../common/Field'
import { Severity } from '../common/Tags'
import { UserPicker, type PickedUser } from '../common/UserPicker'

/** Three large choices, the icon and word of each as everywhere else. */
export const SeverityChoice: React.FC<{
  value: string
  onChange: (value: SeverityValue) => void
}> = ({ value, onChange }) => {
  const name = useId()
  return (
    <fieldset className="min-w-0">
      <legend className="mb-1 font-semibold">Illness severity</legend>
      <div className="grid gap-2 sm:grid-cols-3">
        {(Object.keys(SEVERITY_LABELS) as SeverityValue[]).map((severity) => (
          <label
            key={severity}
            className="flex min-h-14 cursor-pointer items-center gap-3 rounded-control border border-control bg-surface px-4 has-checked:border-accent has-checked:outline has-checked:outline-accent"
          >
            <input
              type="radio"
              name={name}
              className="size-5 accent-accent"
              checked={value === severity}
              onChange={() => onChange(severity)}
            />
            <Severity value={severity} />
          </label>
        ))}
      </div>
    </fieldset>
  )
}

type Choice = Pick<Patient, 'id' | 'name' | 'mrn'>

/** The patients to offer: for a nurse or intern, those of their own ward. */
const patientsFor = (user: User, q?: string): Promise<{ total: number; items: Choice[] }> =>
  (ownWardOnly(user) ? api.shiftCandidates : api.listPatients)({ q, limit: 100 })

function PatientSelect({
  value,
  onChange,
}: {
  value: Choice | null
  onChange: (patient: Choice | null) => void
}) {
  const { user } = useAuth()
  const [query, setQuery] = useState('')
  const q = useDebounced(query).trim()
  const load = useCallback(() => patientsFor(user!, q || undefined), [user, q])
  const { data, error } = useResource(load)
  const found = (data?.items ?? []).toSorted((a, b) => a.name.localeCompare(b.name))
  // Keep the current choice listed even when the search no longer matches it.
  const patients = value && !found.some((p) => p.id === value.id) ? [value, ...found] : found

  return (
    <div className="space-y-2">
      {/* No "patient" in this label: it would be taken for the choice below. */}
      <Field label="Search by name or MRN">
        {(props) => (
          <input
            {...props}
            type="search"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            // Enter would submit the surrounding form.
            onKeyDown={(e) => {
              if (e.key === 'Enter') e.preventDefault()
            }}
            maxLength={MAX_SEARCH}
            className="input-base"
            autoComplete="off"
          />
        )}
      </Field>
      <Field
        label="Patient"
        hint={
          error ||
          (data && data.total > data.items.length
            ? `Showing ${data.items.length} of ${data.total} patients. Search to narrow the list.`
            : undefined)
        }
      >
        {(props) => (
          <select
            {...props}
            value={value?.id ?? ''}
            onChange={(e) => onChange(patients.find((p) => p.id === e.target.value) ?? null)}
            className="input-base"
            required
          >
            <option value="">Select a patient</option>
            {patients.map((patient) => (
              <option key={patient.id} value={patient.id}>
                {patient.name} (MRN {patient.mrn})
              </option>
            ))}
          </select>
        )}
      </Field>
    </div>
  )
}

export const HandoffEditor: React.FC<{
  onSaved: (id: string) => void
  onCancel: () => void
}> = ({ onSaved, onCancel }) => {
  const { user } = useAuth()
  const [patient, setPatient] = useState<Choice | null>(null)
  const [receiver, setReceiver] = useState<PickedUser | null>(null)
  const [priority, setPriority] = useState<Priority>('MEDIUM')
  const [severity, setSeverity] = useState<SeverityValue | ''>('')
  const [summary, setSummary] = useState('')
  const [deadline, setDeadline] = useState('')
  const [isLoading, setIsLoading] = useState(false)
  const [error, setError] = useState('')

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault()
    if (!isValidLocalInput(deadline)) {
      setError(`Follow-up deadline: ${INVALID_DATE_MESSAGE}`)
      return
    }
    setIsLoading(true)
    setError('')
    try {
      const created = await api.createHandoff({
        patient_id: patient!.id,
        assigned_to: receiver!.id,
        priority,
        illness_severity: severity || undefined,
        diagnosis_summary: summary,
        follow_up_deadline: fromLocalInput(deadline),
      })
      onSaved(created.id)
    } catch (err) {
      setError(errorMessage(err))
      setIsLoading(false)
    }
  }

  return (
    <form onSubmit={handleSubmit} className="panel max-w-2xl space-y-5">
      <PatientSelect value={patient} onChange={setPatient} />

      <UserPicker label="Receiver" value={receiver} onChange={setReceiver} excludeId={user?.id} />

      <Field label="Priority">
        {(props) => (
          <select
            {...props}
            value={priority}
            onChange={(e) => setPriority(e.target.value as Priority)}
            className="input-base"
          >
            {Object.entries(PRIORITY_LABELS).map(([value, label]) => (
              <option key={value} value={value}>
                {label}
              </option>
            ))}
          </select>
        )}
      </Field>

      <div className="space-y-2">
        <SeverityChoice value={severity} onChange={setSeverity} />
        <p className="text-sm text-muted">Optional now. Needed before the handoff can be sent.</p>
        {severity && (
          <Button variant="secondary" size="sm" onClick={() => setSeverity('')}>
            Clear severity
          </Button>
        )}
      </div>

      <Field label="Diagnosis summary" hint={`${summary.length}/500`}>
        {(props) => (
          <textarea
            {...props}
            value={summary}
            onChange={(e) => setSummary(e.target.value)}
            className="input-base"
            rows={3}
            maxLength={500}
            required
          />
        )}
      </Field>

      <Field label="Follow-up deadline" hint="Your local time.">
        {(props) => (
          <input
            {...props}
            type="datetime-local"
            max={MAX_LOCAL_INPUT}
            value={deadline}
            onChange={(e) => setDeadline(e.target.value)}
            className="input-base"
            required
          />
        )}
      </Field>

      <p className="text-sm text-muted">
        Allergies, medications, the contingency plan, tasks and notes are written on the draft.
      </p>
      <ErrorMessage message={error} />
      <div className="flex flex-wrap gap-2">
        <Button type="submit" isLoading={isLoading} className="flex-1">
          Create draft
        </Button>
        <Button variant="secondary" onClick={onCancel} disabled={isLoading}>
          Cancel
        </Button>
      </div>
    </form>
  )
}
