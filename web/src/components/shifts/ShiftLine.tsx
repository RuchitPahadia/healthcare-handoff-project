// A quiet line on the page of a handoff that belongs to a shift handover.
import React from 'react'
import { Link } from 'react-router-dom'
import type { Shift } from '../../hooks/useShift'
import { useNow } from '../../hooks/useNow'
import { progressText, runningText } from '../../utils/shift'

export const ShiftLine: React.FC<{
  shift: Shift
  /** Takes the place of simply following the link back. */
  onBack?: (to: string) => void
  /** The button to the next patient. */
  children?: React.ReactNode
}> = ({ shift, onBack, children }) => {
  const now = useNow()
  const list = `/shifts/${shift.id}`
  return (
    <div className="flex flex-wrap items-center gap-x-4 gap-y-2 print:hidden">
      <p>
        Shift handover: {progressText(shift)}
        <span className="block text-sm text-muted">{runningText(shift, now)}</span>
      </p>
      <Link
        to={list}
        className="link inline-flex min-h-11 items-center"
        onClick={(e) => {
          // A new tab leaves this page as it is.
          if (!onBack || e.ctrlKey || e.metaKey || e.shiftKey || e.button !== 0) return
          e.preventDefault()
          onBack(list)
        }}
      >
        Back to the list
      </Link>
      {children}
    </div>
  )
}
