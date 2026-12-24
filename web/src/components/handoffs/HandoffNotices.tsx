import React from 'react'
import type { Handoff } from '../../types'
import { acceptedByOverride } from '../../utils/custody'
import { formatDateTime } from '../../utils/format'
import { Note } from '../common/Note'

const SKIPPED: Record<string, string> = {
  CHECK_REQUIRED: 'the receiver check was not passed',
  UNDECIDED_TASKS: 'some tasks were not decided',
  ESCALATION_OPEN: 'an escalation was open',
}

/** Why the handoff is where it is: returned, escalated, or accepted without the check. */
export const HandoffNotices: React.FC<{ handoff: Handoff }> = ({ handoff }) => {
  const { returned, escalation, override } = handoff

  return (
    <>
      {escalation && (
        <Note kind="stop" title="Escalated">
          <p className="whitespace-pre-line">Reason: {escalation.reason}</p>
          {escalation.action_taken && <p>Action taken: {escalation.action_taken}</p>}
          <p className="text-sm">
            {escalation.by_email ?? 'Raised automatically'}, {formatDateTime(escalation.at)}
          </p>
        </Note>
      )}
      {returned && (
        <Note kind="warn" title="Returned to the sender">
          <p className="whitespace-pre-line">Reason: {returned.reason}</p>
          <p className="text-sm">
            {returned.by_email ?? 'Unknown'}, {formatDateTime(returned.at)}
          </p>
        </Note>
      )}
      {override && (
        <Note
          kind="over"
          title={`Accepted ${acceptedByOverride(handoff) ? '' : 'earlier '}by emergency override`}
        >
          <p>
            {formatDateTime(override.at)}. Reason: {override.reason}
          </p>
          <p>
            Skipped: {override.skipped.map((code) => SKIPPED[code] ?? code).join('; ') || 'nothing'}.
          </p>
        </Note>
      )}
    </>
  )
}
