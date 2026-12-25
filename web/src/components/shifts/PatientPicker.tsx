// The patients of my ward, ticked for a shift handover. The ticks are kept by the page
// that uses it, so that a search never loses one. Nothing of it goes into the address.
import React, { useCallback, useState } from 'react'
import { Link } from 'react-router-dom'
import { api } from '../../api/client'
import { useDebounced } from '../../hooks/useDebounced'
import { useResource } from '../../hooks/useResource'
import { MAX_SEARCH } from '../../utils/filters'
import { MAX_PATIENTS } from '../../utils/shift'
import { ErrorMessage } from '../common/ErrorMessage'
import { Field } from '../common/Field'
import { LoadingLine } from '../common/LoadingLine'
import { Pager } from '../common/Pager'

const PAGE_SIZE = 100

export const PatientPicker: React.FC<{
  chosen: Set<string>
  onChange: (chosen: Set<string>) => void
}> = ({ chosen, onChange }) => {
  const [text, setText] = useState('')
  const [offset, setOffset] = useState(0)
  const q = useDebounced(text).trim()
  const load = useCallback(
    () => api.shiftCandidates({ q: q || undefined, limit: PAGE_SIZE, offset }),
    [q, offset],
  )
  const { data, error, isLoading } = useResource(load)

  const tick = (id: string, on: boolean) => {
    const next = new Set(chosen)
    if (on) next.add(id)
    else next.delete(id)
    onChange(next)
  }

  return (
    <fieldset className="min-w-0 space-y-2">
      <legend className="mb-1 font-semibold">Patients of your ward</legend>
      <Field label="Search by name or MRN">
        {(props) => (
          <input
            {...props}
            type="search"
            className="input-base"
            value={text}
            maxLength={MAX_SEARCH}
            autoComplete="off"
            onChange={(e) => {
              setText(e.target.value)
              setOffset(0)
            }}
            // Enter would submit the surrounding form.
            onKeyDown={(e) => {
              if (e.key === 'Enter') e.preventDefault()
            }}
          />
        )}
      </Field>
      <ErrorMessage message={error} quiet />
      <LoadingLine show={isLoading} />
      {data && !isLoading && data.total === 0 && (
        <p>{q ? 'No patient matches this search.' : 'Your ward has no patients yet.'}</p>
      )}
      {!!data?.items.length && (
        <ul className="rows">
          {data.items.map((patient) => (
            <li key={patient.id} className="flex flex-wrap items-center gap-x-3 px-4">
              <label className="flex min-h-11 min-w-0 flex-1 items-center gap-3 lg:min-h-9">
                <input
                  type="checkbox"
                  className="size-5 shrink-0 accent-accent"
                  checked={chosen.has(patient.id)}
                  // One ticked before it went elsewhere can still be unticked.
                  disabled={!!patient.session_id && !chosen.has(patient.id)}
                  onChange={(e) => tick(patient.id, e.target.checked)}
                />
                <span className="min-w-0 break-words">
                  {patient.name}, MRN {patient.mrn}
                  {patient.held && <span className="text-muted">, yours now</span>}
                </span>
              </label>
              {patient.session_id && (
                <Link
                  to={`/shifts/${patient.session_id}`}
                  className="link inline-flex min-h-11 items-center text-sm lg:min-h-9"
                >
                  In your open shift handover
                </Link>
              )}
            </li>
          ))}
        </ul>
      )}
      {data && (
        <Pager total={data.total} limit={PAGE_SIZE} offset={offset} onChange={setOffset} />
      )}
      <p role="status" className="font-semibold">
        {chosen.size === 1 ? '1 patient chosen' : `${chosen.size} patients chosen`}
      </p>
      {chosen.size > MAX_PATIENTS && (
        <p role="alert" className="font-semibold text-unstable">
          Choose at most {MAX_PATIENTS} patients.
        </p>
      )}
    </fieldset>
  )
}
