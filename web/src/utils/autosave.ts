// What to send to the server for the fields of a draft, one field at a time.
import type { Fact, Handoff, NewFact, UpdateHandoffRequest } from '../types/index.ts'
import {
  FACT_GROUPS,
  isBlankRow,
  missingColumns,
  toFacts,
  toRows,
  type FactRowState,
} from './facts.ts'
import {
  fromLocalInput,
  INVALID_DATE_MESSAGE,
  isValidLocalInput,
  toLocalInput,
} from './format.ts'

/** The fields as the controls hold them. */
export interface DraftValues {
  assigned_to: string
  priority: string
  illness_severity: string
  allergy_status: string
  diagnosis_summary: string
  follow_up_deadline: string
  pending_tests: string
  medication_changes: string
  additional_notes: string
  rows: FactRowState
}

export type DraftField = Exclude<keyof DraftValues, 'rows'>

/** The draft as the server has it. `rows` are the editor's rows behind handoff.facts. */
export interface SavedDraft {
  handoff: Handoff
  rows: FactRowState
}

export interface Change {
  change: Omit<UpdateHandoffRequest, 'expected_version'>
  /** With facts: the rows that were sent. */
  rows?: FactRowState
}

export interface IncompleteRow {
  key: number
  missing: string[]
  /** The entry is saved: sending the list without it would delete it. */
  saved: boolean
}

export interface Plan {
  /** One per field, so that a refused one does not hold back the others. */
  changes: Change[]
  problems: Partial<Record<DraftField, string>>
  incomplete: IncompleteRow[]
}

export const valuesOf = (handoff: Handoff): DraftValues => ({
  assigned_to: handoff.assigned_to,
  priority: handoff.priority,
  illness_severity: handoff.illness_severity ?? '',
  allergy_status: handoff.allergy_status,
  diagnosis_summary: handoff.diagnosis_summary,
  follow_up_deadline: toLocalInput(handoff.follow_up_deadline),
  pending_tests: handoff.pending_tests ?? '',
  medication_changes: handoff.medication_changes ?? '',
  additional_notes: handoff.additional_notes ?? '',
  rows: toRows(handoff.facts),
})

const NOTES = ['pending_tests', 'medication_changes', 'additional_notes'] as const

function planFacts(rows: FactRowState, saved: FactRowState) {
  const incomplete: IncompleteRow[] = []
  const complete: FactRowState = { MEDICATION: [], ALLERGY: [], CONTINGENCY: [] }
  for (const { kind } of FACT_GROUPS) {
    for (const row of rows[kind]) {
      const wasSaved = saved[kind].some((s) => s.key === row.key)
      // A new entry with nothing in it is not wanted yet: no message, nothing to lose.
      if (!wasSaved && isBlankRow(row)) continue
      const missing = missingColumns(kind, row)
      if (missing.length) incomplete.push({ key: row.key, missing, saved: wasSaved })
      else complete[kind].push(row)
    }
  }
  const facts: NewFact[] = toFacts(complete)
  const send =
    !incomplete.some((row) => row.saved) &&
    JSON.stringify(facts) !== JSON.stringify(toFacts(saved))
  return { incomplete, change: send ? { change: { facts }, rows: complete } : null }
}

export function planSave(values: DraftValues, saved: SavedDraft, now: number): Plan {
  const { handoff } = saved
  const changes: Change[] = []
  const problems: Plan['problems'] = {}
  const send = (change: Change['change']) => changes.push({ change })

  if (values.assigned_to !== handoff.assigned_to) {
    if (values.assigned_to) send({ assigned_to: values.assigned_to })
    else problems.assigned_to = 'Choose a receiver. No choice is not saved.'
  }
  if (values.priority !== handoff.priority) {
    send({ priority: values.priority as Handoff['priority'] })
  }
  // A severity can be changed but not removed.
  if (values.illness_severity && values.illness_severity !== handoff.illness_severity) {
    send({ illness_severity: values.illness_severity as NonNullable<Handoff['illness_severity']> })
  }
  if (values.allergy_status !== handoff.allergy_status) {
    send({ allergy_status: values.allergy_status as Handoff['allergy_status'] })
  }

  const summary = values.diagnosis_summary.trim()
  if (summary !== handoff.diagnosis_summary.trim()) {
    if (summary) send({ diagnosis_summary: summary })
    else problems.diagnosis_summary = 'Write a summary. An empty one is not saved.'
  }

  const deadline = values.follow_up_deadline
  // An untouched deadline is not sent, so it is not checked either.
  if (deadline !== toLocalInput(handoff.follow_up_deadline)) {
    if (!deadline) {
      problems.follow_up_deadline = 'Enter a follow-up deadline. An empty one is not saved.'
    } else if (!isValidLocalInput(deadline)) {
      problems.follow_up_deadline = `Not saved. ${INVALID_DATE_MESSAGE}`
    } else if (new Date(deadline).getTime() <= now) {
      problems.follow_up_deadline = 'Not saved. The deadline must be in the future.'
    } else send({ follow_up_deadline: fromLocalInput(deadline) })
  }

  for (const name of NOTES) {
    const text = values[name].trim()
    if (text !== (handoff[name] ?? '').trim()) send({ [name]: text || null })
  }

  const facts = planFacts(values.rows, saved.rows)
  if (facts.change) changes.push(facts.change)
  return { changes, problems, incomplete: facts.incomplete }
}

/** Something on screen is not on the server. */
export const isUnsaved = ({ changes, problems, incomplete }: Plan) =>
  changes.length > 0 || Object.keys(problems).length > 0 || incomplete.length > 0

const content = (h: Handoff) =>
  JSON.stringify([
    h.assigned_to,
    h.priority,
    h.illness_severity,
    h.allergy_status,
    h.diagnosis_summary,
    h.follow_up_deadline,
    h.pending_tests,
    h.medication_changes,
    h.additional_notes,
    toFacts(toRows(h.facts)),
  ])

/** False if someone else has changed what this page edits. */
export const sameContent = (a: Handoff, b: Handoff) => content(a) === content(b)

/** The row behind each saved fact. Matched by kind and order: ids are new on every save. */
export function rowKeys(facts: Fact[], rows: FactRowState): Map<string, number> {
  const keys = new Map<string, number>()
  for (const { kind } of FACT_GROUPS) {
    facts
      .filter((fact) => fact.kind === kind)
      .forEach((fact, index) => {
        const row = rows[kind][index]
        if (row) keys.set(fact.id, row.key)
      })
  }
  return keys
}
