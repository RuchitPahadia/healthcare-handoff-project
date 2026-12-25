import React from 'react'
import { Link } from 'react-router-dom'
import type { HandoffEntry } from '../../types'
import { useAuth } from '../../hooks/useAuth'
import { acceptedByOverride } from '../../utils/custody'
import type { LockedCheck, UnopenedTasks } from '../../utils/home'
import { PRIORITY_LABELS } from '../../utils/format'
import { personName } from '../../utils/people'
import { mayOpen } from '../../utils/permissions'
import { buttonClass } from '../../utils/ui'
import { Due, OverrideTag, Severity, Status } from '../common/Tags'

type Heading = 'h2' | 'h3'

// Severity, patient, deadline and people, one action. Stacked on phones.
const ROW_GRID =
  'row grid items-center gap-x-5 gap-y-2 md:grid-cols-[8.25rem_minmax(0,1.4fr)_minmax(0,1fr)_10rem]'

const Person: React.FC<{ name: string | null; email: string | null }> = ({ name, email }) => (
  <span title={email ?? undefined}>{personName(name)}</span>
)

interface HandoffRowProps {
  handoff: HandoffEntry
  now: number
  action: { to: string; label: string; primary?: boolean }
  /** A further line under the people. */
  extra?: React.ReactNode
  heading?: Heading
}

export const HandoffRow: React.FC<HandoffRowProps> = ({
  handoff,
  now,
  action,
  extra,
  heading: Title = 'h3',
}) => {
  const { user } = useAuth()
  // Someone who only owns a task sees the row, but the server does not open the handoff.
  const open = mayOpen(handoff, user!)
  const name = handoff.patient_name ?? 'Unknown patient'
  const { status, priority, responsible_id: holder } = handoff
  const otherHolder = holder !== handoff.created_by && holder !== handoff.assigned_to

  return (
    <li className={ROW_GRID}>
      <div className="justify-self-start">
        <Severity value={handoff.illness_severity} />
      </div>

      <div className="min-w-0 break-words">
        <Title>
          {open ? (
            <Link to={`/handoffs/${handoff.id}`} className="link inline-flex min-h-11 items-center">
              {name}
            </Link>
          ) : (
            name
          )}
        </Title>
        {handoff.opened === false ? (
          <p className="text-muted">Open the handoff to read it</p>
        ) : handoff.diagnosis_summary ? (
          <p className="line-clamp-2">{handoff.diagnosis_summary}</p>
        ) : (
          <p className="text-muted">No summary yet</p>
        )}
      </div>

      <div className="min-w-0 space-y-0.5 text-sm break-words">
        {/* A finished handoff cannot be late. */}
        {status !== 'COMPLETED' && (
          <p>
            <Due value={handoff.follow_up_deadline} now={now} />
          </p>
        )}
        <p>
          <Status value={status} />
        </p>
        <p className="text-muted">
          From <Person name={handoff.created_by_name} email={handoff.created_by_email} /> to{' '}
          <Person name={handoff.assigned_to_name} email={handoff.assigned_to_email} />
        </p>
        {otherHolder && (
          <p className="text-muted">
            Responsible:{' '}
            <Person name={handoff.responsible_name} email={handoff.responsible_email} />
          </p>
        )}
        {priority && (
          <p className={priority === 'CRITICAL' ? 'font-semibold' : ''}>
            {PRIORITY_LABELS[priority]} priority
          </p>
        )}
        {acceptedByOverride(handoff) && (
          <p>
            <OverrideTag />
          </p>
        )}
        {status === 'ESCALATED' && handoff.escalation?.reason && (
          <p className="text-unstable">Reason: {handoff.escalation.reason}</p>
        )}
        {status === 'DRAFT' && handoff.returned && (
          <p>{handoff.returned.reason ? `Returned: ${handoff.returned.reason}` : 'Returned'}</p>
        )}
        {extra}
      </div>

      {open ? (
        <Link to={action.to} className={buttonClass(action.primary ? 'primary' : 'secondary')}>
          {action.label}
          <span className="sr-only"> for {name}</span>
        </Link>
      ) : (
        <p className="text-sm text-muted">You only own a task here.</p>
      )}
    </li>
  )
}

/** Tasks the user owns in a handoff they have to open first: whose, and how many. */
export const UnopenedTasksRow: React.FC<{ entry: UnopenedTasks }> = ({ entry }) => {
  const name = entry.patient_name ?? 'Unknown patient'
  return (
    <li className="row flex flex-col gap-2 md:flex-row md:items-center md:justify-between md:gap-5">
      <div className="min-w-0 break-words">
        <h3>{name}</h3>
        <p className="text-muted">
          {entry.tasks === 1 ? 'One task of yours is' : `${entry.tasks} tasks of yours are`} in a
          handoff you have not opened
        </p>
      </div>
      <Link to={`/handoffs/${entry.handoff_id}`} className={`${buttonClass('secondary')} shrink-0`}>
        Read handoff
        <span className="sr-only"> for {name}</span>
      </Link>
    </li>
  )
}

/**
 * All that may be shown of what an open check hides: the patient, and how many handoffs.
 */
export const LockedRow: React.FC<{ entry: LockedCheck; heading?: Heading }> = ({
  entry,
  heading: Title = 'h3',
}) => {
  const name = entry.patient_name ?? 'A patient'
  return (
    <li className="row flex flex-col gap-2 md:flex-row md:items-center md:justify-between md:gap-5">
      <div className="min-w-0 break-words">
        <Title>{name}</Title>
        <p className="text-muted">Hidden while your check is open</p>
        {entry.handoffs > 1 && <p className="text-muted">{entry.handoffs} handoffs</p>}
      </div>
      {/* A full page load: it drops whatever this page still holds in memory. */}
      <a href={`/checks/${entry.check_id}`} className={`${buttonClass('secondary')} shrink-0`}>
        Continue the check
        <span className="sr-only"> for {name}</span>
      </a>
    </li>
  )
}
