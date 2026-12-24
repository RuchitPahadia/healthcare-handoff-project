import assert from 'node:assert/strict'
import { test } from 'node:test'
import type { Handoff } from '../src/types/index.ts'
import {
  isUnsaved,
  planSave,
  rowKeys,
  sameContent,
  valuesOf,
  type DraftValues,
} from '../src/utils/autosave.ts'
import { newRow } from '../src/utils/facts.ts'

const handoff = {
  assigned_to: 'u2',
  priority: 'MEDIUM',
  illness_severity: null,
  allergy_status: 'UNKNOWN',
  diagnosis_summary: 'Fever',
  follow_up_deadline: '2030-01-01T10:00:00.000Z',
  pending_tests: null,
  medication_changes: null,
  additional_notes: 'Call family',
  facts: [{ id: 'f1', kind: 'ALLERGY', payload: { substance: 'Latex' } }],
} as unknown as Handoff

const now = Date.parse('2029-01-01T00:00:00Z')

function start() {
  const values = valuesOf(handoff)
  return { values, saved: { handoff, rows: values.rows } }
}

const plan = (edit: (values: DraftValues) => Partial<DraftValues>) => {
  const { values, saved } = start()
  return planSave({ ...values, ...edit(values) }, saved, now)
}

const sent = (edit: (values: DraftValues) => Partial<DraftValues>) =>
  plan(edit).changes.map((c) => c.change)

test('an untouched draft sends nothing, nor do added spaces or an empty new entry', () => {
  assert.equal(isUnsaved(plan(() => ({}))), false)
  const same = plan(({ rows }) => ({
    diagnosis_summary: ' Fever ',
    rows: { ...rows, MEDICATION: [newRow()] },
  }))
  assert.equal(isUnsaved(same), false)
})

test('each changed field is sent by itself', () => {
  assert.deepEqual(
    sent(() => ({ priority: 'HIGH', illness_severity: 'WATCHER', additional_notes: '  ' })),
    [{ priority: 'HIGH' }, { illness_severity: 'WATCHER' }, { additional_notes: null }],
  )
})

test('an empty or past value of a required field is not sent', () => {
  const bad = plan(() => ({ diagnosis_summary: '  ', follow_up_deadline: '', assigned_to: '' }))
  assert.deepEqual(bad.changes, [])
  assert.deepEqual(Object.keys(bad.problems).sort(), [
    'assigned_to',
    'diagnosis_summary',
    'follow_up_deadline',
  ])
  assert.match(
    plan(() => ({ follow_up_deadline: '2028-01-01T10:00' })).problems.follow_up_deadline!,
    /future/,
  )
})

test('a half-filled new entry is left out while the others are sent', () => {
  const result = plan(({ rows }) => ({
    rows: {
      ...rows,
      ALLERGY: [...rows.ALLERGY, newRow({ substance: 'Penicillin' })],
      MEDICATION: [newRow({ drug: 'Ibuprofen' })],
    },
  }))
  assert.deepEqual(result.changes[0].change.facts, [
    { kind: 'ALLERGY', payload: { substance: 'Latex' } },
    { kind: 'ALLERGY', payload: { substance: 'Penicillin' } },
  ])
  assert.deepEqual(result.changes[0].rows?.MEDICATION, [])
  assert.deepEqual(result.incomplete[0].missing, ['Change'])
  assert.equal(result.incomplete[0].saved, false)
})

test('the whole list is held when a saved entry is half-filled', () => {
  const result = plan(({ rows }) => ({
    rows: {
      ...rows,
      ALLERGY: [{ key: rows.ALLERGY[0].key, values: { substance: '' } }],
      CONTINGENCY: [newRow({ condition: 'Fever', action: 'Call' })],
    },
  }))
  assert.deepEqual(result.changes, [])
  assert.equal(result.incomplete[0].saved, true)
})

test('removing a saved entry sends the shorter list', () => {
  assert.deepEqual(
    sent(({ rows }) => ({ rows: { ...rows, ALLERGY: [] } })),
    [{ facts: [] }],
  )
})

test('a change by someone else is seen, a new fact id alone is not one', () => {
  assert.equal(sameContent(handoff, { ...handoff, version: 9 }), true)
  const renamed = { ...handoff, facts: [{ ...handoff.facts[0], id: 'f2' }] }
  assert.equal(sameContent(handoff, renamed), true)
  assert.equal(sameContent(handoff, { ...handoff, priority: 'LOW' }), false)
})

test('new fact ids are matched to their rows by kind and order', () => {
  const rows = { MEDICATION: [newRow()], ALLERGY: [newRow()], CONTINGENCY: [] }
  const keys = rowKeys(
    [
      { id: 'a', kind: 'ALLERGY', payload: { substance: 'Latex' } },
      { id: 'm', kind: 'MEDICATION', payload: { drug: 'X', action: 'STOP' } },
    ],
    rows,
  )
  assert.equal(keys.get('a'), rows.ALLERGY[0].key)
  assert.equal(keys.get('m'), rows.MEDICATION[0].key)
})
