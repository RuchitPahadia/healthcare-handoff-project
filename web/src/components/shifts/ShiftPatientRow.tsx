import React from 'react'
import { Link } from 'react-router-dom'
import { Undo2 } from 'lucide-react'
import type { HandoffEntry, User } from '../../types'
import { acceptedByOverride } from '../../utils/custody'
import { personName } from '../../utils/people'
import { mayOpen } from '../../utils/permissions'
import { isRefused } from '../../utils/shift'
import { buttonClass } from '../../utils/ui'
import { Due, OverrideTag, Severity, Status } from '../common/Tags'

/** What the user does with this one, in the words of its button. */
function actionFor(handoff: HandoffEntry, userId: string) {
  if (handoff.status === 'DRAFT' && handoff.created_by === userId) return 'Write'
  if (handoff.status === 'PENDING_REVIEW' && handoff.assigned_to === userId) return 'Read handoff'
  return 'Open'
}

const GRID =
  'grid items-center gap-x-3 gap-y-1 px-4 md:grid-cols-[8rem_minmax(0,2.32fr)_minmax(0,1.72fr)_minmax(0,2.42fr)_minmax(0,1fr)_7.5rem]'

/** The column names, from the width where there are columns. Each row says them too. */
export const ShiftHeadings: React.FC = () => (
  <li aria-hidden="true" className={`${GRID} hidden py-1 text-sm font-semibold md:grid`}>
    <span>Severity</span>
    <span>Patient</span>
    <span>Deadline</span>
    <span>Status</span>
    <span>Responsible</span>
  </li>
)

/** A compact row: 36 px high on a desktop, with targets of 44 px below that. */
export const ShiftPatientRow: React.FC<{ handoff: HandoffEntry; user: User; now: number }> = ({
  handoff,
  user,
  now,
}) => {
  const name = handoff.patient_name ?? 'Unknown patient'
  const { status } = handoff
  return (
    <li
      data-handoff={handoff.id}
      className={`${GRID} py-2 lg:min-h-9 lg:py-0`}
    >
      <div className="justify-self-start">
        <Severity value={handoff.illness_severity} />
      </div>
      <div className="min-w-0 break-words">
        <h3 className="inline">{name}</h3>
        {handoff.patient_mrn && (
          <span className="text-sm text-muted">, MRN {handoff.patient_mrn}</span>
        )}
      </div>
      <p className="text-sm">
        {status !== 'COMPLETED' && <Due value={handoff.follow_up_deadline} now={now} />}
      </p>
      <p className="text-sm">
        {isRefused(handoff) ? (
          <span className="inline-flex items-center gap-1.5 text-muted">
            <Undo2 size={18} aria-hidden="true" className="shrink-0" />
            Returned
          </span>
        ) : acceptedByOverride(handoff) ? (
          <OverrideTag />
        ) : (
          <Status value={status} />
        )}
      </p>
      <p className="min-w-0 text-sm break-words" title={handoff.responsible_email ?? undefined}>
        <span className="md:sr-only">Responsible: </span>
        {personName(handoff.responsible_name)}
      </p>
      {mayOpen(handoff, user) ? (
        <Link
          to={`/handoffs/${handoff.id}`}
          className={`${buttonClass('secondary', 'sm')} lg:min-h-8 lg:py-0`}
        >
          {actionFor(handoff, user.id)}
          <span className="sr-only"> for {name}</span>
        </Link>
      ) : (
        <p className="text-sm text-muted">Not yours to open</p>
      )}
    </li>
  )
}
