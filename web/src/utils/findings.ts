import type { Fact, Finding, HandoffItem } from '../types'

export const findingKey = (f: { code: string; field: string }) => `${f.code}|${f.field}`

/** findingKey with a fact's row in place of its id, which is new on every save. */
export function reasonKey(f: { code: string; field: string }, rowKeys: Map<string, number>) {
  const field = f.field.replace(
    /^facts\[(.+?)\]/,
    (whole, id: string) => (rowKeys.has(id) ? `facts[${rowKeys.get(id)}]` : whole),
  )
  return findingKey({ code: f.code, field })
}

const words = (name: string) => name.replace(/_/g, ' ')

// Where each field of a finding is on the draft page: its control and its section.
const PLACES: Record<string, { control: string; section: string; label: string }> = {
  illness_severity: { control: 'illness_severity', section: 'summary', label: 'Illness severity' },
  summary: { control: 'diagnosis_summary', section: 'summary', label: 'Summary' },
  follow_up_deadline: {
    control: 'follow_up_deadline',
    section: 'summary',
    label: 'Follow-up deadline',
  },
  receiver_id: { control: 'assigned_to', section: 'patient', label: 'Receiver' },
  allergy_status: { control: 'allergy_status', section: 'allergies', label: 'Allergy status' },
  // About something absent: only the contingency rules use "facts".
  facts: { control: 'add-CONTINGENCY', section: 'contingency', label: 'Contingency plan' },
  items: { control: 'add-task', section: 'tasks', label: 'Tasks' },
  medication_changes: {
    control: 'medication_changes',
    section: 'notes',
    label: 'Medication notes',
  },
  pending_tests: { control: 'pending_tests', section: 'notes', label: 'Pending test notes' },
  additional_notes: { control: 'additional_notes', section: 'notes', label: 'Additional notes' },
}

const LISTED = /^(facts|items)\[(.+?)\](?:\.(.+))?$/

const SECTIONS = { MEDICATION: 'medications', ALLERGY: 'allergies', CONTINGENCY: 'contingency' }

/**
 * The control (its data-field) and the section of a finding. `rowKeys` gives the editor's
 * row for a fact: a fact gets a new id on every save, its row keeps its key.
 */
export function findingTarget(field: string, facts: Fact[], rowKeys: Map<string, number>) {
  const match = LISTED.exec(field)
  if (!match) return PLACES[field] ?? { control: field, section: 'send' }
  const [, list, id, part] = match
  if (list === 'items') return { control: `item-${id}`, section: 'tasks' }
  const fact = facts.find((f) => f.id === id)
  return {
    control: `fact-${rowKeys.get(id)}-${part}`,
    section: fact ? SECTIONS[fact.kind] : 'contingency',
  }
}

/** "facts[<id>].dose" as a person would say it. */
export function fieldLabel(field: string, facts: Fact[], items: HandoffItem[]): string {
  const match = LISTED.exec(field)
  if (!match) return PLACES[field]?.label ?? words(field)
  const [, list, id, part] = match
  let name: string
  if (list === 'items') {
    const item = items.find((i) => i.id === id)
    name = item ? `Task "${item.title}"` : 'A task'
  } else {
    const fact = facts.find((f) => f.id === id)
    if (!fact) name = 'An entry'
    else if (fact.kind === 'MEDICATION') name = `Medication "${fact.payload.drug}"`
    else if (fact.kind === 'ALLERGY') name = `Allergy "${fact.payload.substance}"`
    else name = `Contingency plan "${fact.payload.condition}"`
  }
  return part ? `${name}, ${words(part)}` : name
}

export const findingText = (f: Finding) => (f.fix ? `${f.message} ${f.fix}` : f.message)
