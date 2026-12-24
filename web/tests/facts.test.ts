import assert from 'node:assert/strict'
import { test } from 'node:test'
import type { Fact } from '../src/types/index.ts'
import { isBlankRow, missingColumns, newRow, toFacts, toRows } from '../src/utils/facts.ts'

test('rows become facts in the order of the groups, without blank values', () => {
  const facts: Fact[] = [
    { id: '1', kind: 'CONTINGENCY', payload: { condition: 'Fever', action: 'Take cultures' } },
    { id: '2', kind: 'MEDICATION', payload: { drug: ' Ibuprofen ', action: 'STOP', reason: '' } },
    { id: '3', kind: 'ALLERGY', payload: { substance: 'Penicillin' } },
  ]
  assert.deepEqual(toFacts(toRows(facts)), [
    { kind: 'MEDICATION', payload: { drug: 'Ibuprofen', action: 'STOP' } },
    { kind: 'ALLERGY', payload: { substance: 'Penicillin' } },
    { kind: 'CONTINGENCY', payload: { condition: 'Fever', action: 'Take cultures' } },
  ])
})

test('says which required columns are empty', () => {
  assert.deepEqual(missingColumns('MEDICATION', newRow({ dose: '5 mg' })), ['Drug', 'Change'])
  assert.deepEqual(missingColumns('CONTINGENCY', newRow({ condition: 'Fever', action: ' ' })), [
    'Do this',
  ])
  assert.deepEqual(missingColumns('ALLERGY', newRow({ substance: 'Latex' })), [])
  assert.equal(isBlankRow(newRow()), true)
  assert.equal(isBlankRow(newRow({ reaction: 'rash' })), false)
})
