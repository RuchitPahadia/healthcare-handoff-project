// Between the editor's text rows and the fact payloads of the contract.
import type { Fact, NewFact } from '../types'
import { ACTION_LABELS, ALLERGY_SEVERITY_LABELS } from './format.ts'

export interface Column {
  name: string
  label: string
  required?: boolean
  /** What the server takes; one cell over it refuses the whole list. */
  max?: number
  /** A choice list instead of free text; the first option is the empty one. */
  options?: [value: string, label: string][]
}

export type Row = { key: number; values: Record<string, string> }

let lastKey = 0
export const newRow = (values: Record<string, string> = {}): Row => ({ key: ++lastKey, values })

const choices = (empty: string, labels: Record<string, string>): [string, string][] => [
  ['', empty],
  ...Object.entries(labels),
]

export const FACT_GROUPS: {
  kind: NewFact['kind']
  title: string
  noun: string
  columns: Column[]
}[] = [
  {
    kind: 'MEDICATION',
    title: 'Medication changes',
    noun: 'Medication',
    columns: [
      { name: 'drug', label: 'Drug', required: true, max: 200 },
      {
        name: 'action',
        label: 'Change',
        required: true,
        options: choices('Choose a change', ACTION_LABELS),
      },
      { name: 'dose', label: 'Dose', max: 100 },
      { name: 'route', label: 'Route', max: 50 },
      { name: 'frequency', label: 'Frequency', max: 100 },
      { name: 'reason', label: 'Reason', max: 500 },
    ],
  },
  {
    kind: 'ALLERGY',
    title: 'Allergies',
    noun: 'Allergy',
    columns: [
      { name: 'substance', label: 'Substance', required: true, max: 200 },
      { name: 'reaction', label: 'Reaction', max: 500 },
      {
        name: 'severity',
        label: 'Severity of reaction',
        options: choices('Not recorded', ALLERGY_SEVERITY_LABELS),
      },
    ],
  },
  {
    kind: 'CONTINGENCY',
    title: 'Contingency plan',
    noun: 'Plan',
    columns: [
      { name: 'condition', label: 'If this happens', required: true, max: 500 },
      { name: 'action', label: 'Do this', required: true, max: 1000 },
    ],
  },
]

export type FactRowState = Record<NewFact['kind'], Row[]>

export function toRows(facts: Fact[] = []): FactRowState {
  const of = (kind: NewFact['kind']) =>
    facts
      .filter((f) => f.kind === kind)
      .map((f) =>
        newRow(
          Object.fromEntries(Object.entries(f.payload).map(([k, v]) => [k, String(v ?? '')])),
        ),
      )
  return { MEDICATION: of('MEDICATION'), ALLERGY: of('ALLERGY'), CONTINGENCY: of('CONTINGENCY') }
}

/** Blank optional values are left out. Columns decide the order, so results compare. */
export function toFacts(rows: FactRowState): NewFact[] {
  return FACT_GROUPS.flatMap(({ kind, columns }) =>
    rows[kind].map(
      (row) =>
        ({
          kind,
          payload: Object.fromEntries(
            columns
              .map(({ name }) => [name, (row.values[name] ?? '').trim()])
              .filter(([, value]) => value),
          ),
        }) as NewFact,
    ),
  )
}

const filled = (row: Row, name: string) => !!(row.values[name] ?? '').trim()

/** An entry nothing has been typed into. */
export const isBlankRow = (row: Row) => Object.keys(row.values).every((name) => !filled(row, name))

/** The labels of the required columns still empty. */
export const missingColumns = (kind: NewFact['kind'], row: Row) =>
  FACT_GROUPS.find((group) => group.kind === kind)!
    .columns.filter((column) => column.required && !filled(row, column.name))
    .map((column) => column.label)
