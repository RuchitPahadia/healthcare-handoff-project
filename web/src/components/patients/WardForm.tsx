import React, { useState } from 'react'
import { api } from '../../api/client'
import { errorMessage } from '../../api/errors'
import { useBlockClose } from '../../hooks/useBlockClose'
import { useResource } from '../../hooks/useResource'
import { useToast } from '../../hooks/useToast'
import type { Patient } from '../../types'
import { Button } from '../common/Button'
import { ErrorMessage } from '../common/ErrorMessage'
import { Field } from '../common/Field'

/** An admin moves a patient into a ward, or out of one. */
export const WardForm: React.FC<{ patient: Patient; onDone: () => void }> = ({
  patient,
  onDone,
}) => {
  const { data, error: loadError } = useResource(api.listWards)
  const [ward, setWard] = useState(patient.ward_id ?? '')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const { addToast } = useToast()
  useBlockClose(busy)

  const save = async (e: React.FormEvent) => {
    e.preventDefault()
    setBusy(true)
    setError('')
    try {
      await api.setPatientWard(patient.id, ward || null)
      addToast('Ward changed', 'success')
      onDone()
    } catch (failure) {
      setError(errorMessage(failure))
      setBusy(false)
    }
  }

  return (
    <form onSubmit={save} className="space-y-4">
      <p className="break-words">
        {patient.name}, MRN {patient.mrn}
      </p>
      <ErrorMessage message={loadError || error} />
      <Field label="Ward">
        {(props) => (
          <select
            {...props}
            className="input-base"
            value={ward}
            disabled={!data}
            onChange={(e) => setWard(e.target.value)}
          >
            <option value="">No ward</option>
            {data?.items.map((w) => (
              <option key={w.id} value={w.id}>
                {w.name}
              </option>
            ))}
          </select>
        )}
      </Field>
      <Button type="submit" className="w-full" isLoading={busy} disabled={!data}>
        Save the ward
      </Button>
    </form>
  )
}
