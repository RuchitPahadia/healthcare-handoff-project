import React from 'react'
import { buttonClass } from '../../utils/ui'
import { Button } from '../common/Button'
import { Note } from '../common/Note'

export const LOCKED_SAVE =
  'Not saved. You have a check open for this patient. Finish it in another tab, then save again.'

/** A save was refused by an open check. The page stays, with what was typed. */
export const LockedNote: React.FC<{ checkId: string; onRetry?: () => void }> = ({
  checkId,
  onRetry,
}) => (
  <Note kind="stop" title="A check is open">
    <p>{LOCKED_SAVE}</p>
    <div className="flex flex-wrap gap-2 pt-1">
      {/* A new tab: leaving this page would lose what was typed. */}
      <a
        href={`/checks/${encodeURIComponent(checkId)}`}
        target="_blank"
        rel="noreferrer"
        className={buttonClass('secondary', 'sm')}
      >
        Open the check in a new tab
      </a>
      {onRetry && (
        <Button variant="secondary" size="sm" onClick={onRetry}>
          Save again
        </Button>
      )}
    </div>
  </Note>
)
