import assert from 'node:assert/strict'
import { test } from 'node:test'
import type { Patient } from '../src/types/index.ts'
import { matchPatients } from '../src/utils/patients.ts'

const patients = [
  { id: 'a', name: 'Farida Khan', mrn: 'SYN-1001' },
  { id: 'b', name: 'Ramesh Kumar', mrn: 'SYN-1042' },
] as Patient[]

const ids = (query: string) => matchPatients(patients, query).map((p) => p.id)

test('patients are found by part of the name or the MRN, whatever the case', () => {
  assert.deepEqual(ids(''), ['a', 'b'])
  assert.deepEqual(ids('  '), ['a', 'b'])
  assert.deepEqual(ids(' kuMAR '), ['b'])
  assert.deepEqual(ids('syn-100'), ['a'])
  assert.deepEqual(ids('a k'), ['a'])
  assert.deepEqual(ids('nobody'), [])
})
