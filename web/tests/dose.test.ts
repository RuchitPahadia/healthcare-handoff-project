import assert from 'node:assert/strict'
import { test } from 'node:test'
import { doseHint } from '../src/utils/dose.ts'

const safer = (text: string) => `Safer written as "${text}"`

test('suggests a safer way to write a dose', () => {
  for (const [written, better] of [
    ['.5 mg', '0.5 mg'],
    ['5.0 mg', '5 mg'],
    ['10.0 mg', '10 mg'],
    ['2.50 mg', '2.5 mg'],
    ['0.50 mg', '0.5 mg'],
    ['5.0-10.0 mg', '5-10 mg'],
    ['2.5-.5 mg', '2.5-0.5 mg'],
    ['10U', '10 units'],
    ['10 U', '10 units'],
    ['10 IU', '10 units'],
    ['5 i.u.', '5 units'],
    ['100 U/ml', '100 units/ml'],
    ['50 µg', '50 mcg'],
    ['50μg', '50 mcg'],
    ['µg/kg/min', 'mcg/kg/min'],
    ['.5 µg', '0.5 mcg'],
    ['5.0 mg.', '5 mg.'],
  ]) {
    assert.equal(doseHint(written), safer(better), written)
  }
})

test('says nothing about a dose written well', () => {
  for (const written of [
    '',
    '0.5 mg',
    '1.5 mg',
    '10.05 mg',
    '1000 mg',
    '100 mg',
    '10 units',
    '1 unit',
    '50 mcg',
    'PRN',
    '1 g IV',
    'q.8h',
    '5 mg/ml',
  ]) {
    assert.equal(doseHint(written), null, written)
  }
})
