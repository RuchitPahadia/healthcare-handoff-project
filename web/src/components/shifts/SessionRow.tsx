import React from 'react'
import { Link } from 'react-router-dom'
import type { ShiftSession } from '../../types'
import { useAuth } from '../../hooks/useAuth'
import { progressText, runningText, withText } from '../../utils/shift'
import { whenText } from '../../utils/time'
import { buttonClass } from '../../utils/ui'

/** One shift handover in a list. It says nothing about any patient. */
export const SessionRow: React.FC<{ session: ShiftSession; now: number }> = ({ session, now }) => {
  const { user } = useAuth()
  const other = withText(session, user!.id)
  const started = whenText(session.started_at, now)
  return (
    <li className="row grid items-center gap-x-5 gap-y-1 md:grid-cols-[minmax(0,1.4fr)_8rem_minmax(0,1.4fr)_10rem]">
      <h3 className="break-words">{other}</h3>
      <p>{progressText(session)}</p>
      <p className="text-sm">
        Started {started}
        {session.ended_at && <span className="block">{runningText(session, now)}</span>}
      </p>
      <Link to={`/shifts/${session.id}`} className={buttonClass('secondary')}>
        Open
        <span className="sr-only">
          {' '}
          the shift handover {other}, started {started}
        </span>
      </Link>
    </li>
  )
}
