import type { HistoryEntry, HistoryEvent } from '../types'
import { personName } from './people.ts'
import { durationText } from './time.ts'

const SENTENCES: Record<HistoryEvent, (by: string, to: string) => string> = {
  CREATED: (by) => `Draft created by ${by}`,
  SENT: (by) => `Sent by ${by}`,
  QUESTION_ASKED: (by) => `Question to the sender from ${by}`,
  QUESTION_ANSWERED: (by) => `Question answered by ${by}`,
  RETURNED: (by) => `Returned to the sender by ${by}`,
  CHECK_FAILED: (by) => `Check not passed by ${by}`,
  CHECK_PASSED: (by) => `Check passed by ${by}`,
  ACCEPTED: (by) => `Accepted by ${by} after passing the check`,
  ACCEPTED_BY_OVERRIDE: (by) => `Accepted by ${by} with the emergency override`,
  ESCALATED: (by) => `Escalated by ${by}`,
  ESCALATION_RESOLVED: (by) => `Escalation resolved by ${by}`,
  REASSIGNED: (by, to) => `Responsibility moved to ${to} by ${by}`,
  COMPLETED: (by) => `Completed by ${by}`,
}

/** One line of the history, as the server tells it. */
export function historyText({ event, by_name: by, to_name: to, seconds }: HistoryEntry): string {
  // Only the system escalates without a person.
  if (event === 'ESCALATED' && !by) return 'Escalated automatically'
  const text = SENTENCES[event](personName(by), personName(to))
  return seconds === null ? text : `${text}, took ${durationText(seconds)}`
}
