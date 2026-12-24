import React, { useCallback } from 'react'
import { ShieldCheck, TriangleAlert } from 'lucide-react'
import { api } from '../../api/client'
import { useNow } from '../../hooks/useNow'
import { useResource } from '../../hooks/useResource'
import type { Handoff } from '../../types'
import { ALLERGY_STATUS_LABELS } from '../../utils/format'
import { ageText } from '../../utils/time'
import { PageHeading } from '../common/PageHeading'
import { Severity } from '../common/Tags'

const NAMED = 2

/** Never blank: a missing allergy status must not look like "none". */
const Allergies: React.FC<{ handoff: Handoff }> = ({ handoff }) => {
  const allergies = handoff.facts.flatMap((f) => (f.kind === 'ALLERGY' ? [f.payload] : []))
  const label = ALLERGY_STATUS_LABELS[handoff.allergy_status]

  if (handoff.allergy_status === 'NONE_KNOWN' && allergies.length === 0) {
    return (
      <p className="flex items-center gap-2">
        <ShieldCheck size={20} aria-hidden="true" className="shrink-0 text-muted" />
        {label}
      </p>
    )
  }
  if (allergies.length === 0) {
    return (
      <p className="flex items-center gap-2 font-semibold text-watcher">
        <TriangleAlert size={20} aria-hidden="true" className="shrink-0" />
        {label}
        {handoff.allergy_status === 'HAS_ALLERGIES' && ', none listed'}
      </p>
    )
  }
  return (
    <p className="flex min-w-0 items-center gap-2 font-semibold">
      <TriangleAlert size={20} aria-hidden="true" className="shrink-0 text-unstable" />
      {allergies.length > NAMED ? (
        <a href="#allergies" className="link">
          {allergies.length} allergies recorded
        </a>
      ) : (
        <span className="min-w-0 break-words">
          Allergic to{' '}
          {allergies
            .map(({ substance, reaction }) => (reaction ? `${substance}: ${reaction}` : substance))
            .join('; ')}
        </span>
      )}
    </p>
  )
}

/** Stays at the top while scrolling: whose handoff this is, how sick, and allergic to what. */
export const PatientLine: React.FC<{ handoff: Handoff }> = ({ handoff }) => {
  const { patient_id: id } = handoff
  const load = useCallback(() => api.getPatient(id), [id])
  const { data: patient, isLoading } = useResource(load)
  const now = useNow()

  return (
    <div className="sticky top-0 z-20 flex flex-wrap items-center gap-x-5 gap-y-1.5 border-b border-line bg-surface px-4 py-3 sm:px-6 lg:px-8 print:static print:px-0">
      <Severity value={handoff.illness_severity} />
      <PageHeading className="min-w-0 text-xl break-words lg:text-2xl">
        {handoff.patient_name ?? 'Patient handoff'}
      </PageHeading>
      {patient ? (
        <p>
          {ageText(patient.date_of_birth, now)}, MRN {patient.mrn}
        </p>
      ) : (
        !isLoading && <p className="text-muted">Age and MRN could not be loaded</p>
      )}
      <div className="w-full min-w-0 lg:ml-auto lg:w-auto lg:max-w-1/2">
        <Allergies handoff={handoff} />
      </div>
    </div>
  )
}
