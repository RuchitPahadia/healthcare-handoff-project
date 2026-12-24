import assert from 'node:assert/strict'
import { test } from 'node:test'
import type { AnswerType } from '../src/types/index.ts'
import { answerBody, answerProblem, EMPTY_ANSWER } from '../src/utils/answers.ts'

const filled = {
  option: 'b',
  text: '  Furosemide ',
  amount: ' 0.5 ',
  unit: 'mg',
  time: '2026-12-25T10:41',
  userId: 'u1',
}

test('each type of question sends its own form, and nothing else', () => {
  assert.deepEqual(answerBody('CHOICE', filled), { option_id: 'b' })
  assert.deepEqual(answerBody('NAME', filled), { text: 'Furosemide' })
  assert.deepEqual(answerBody('DOSE', filled), { amount: '0.5', unit: 'mg' })
  assert.deepEqual(answerBody('TIME', filled), { local_time: '2026-12-25T10:41' })
  assert.deepEqual(answerBody('PERSON', filled), { user_id: 'u1' })
})

test('an incomplete answer is not sent', () => {
  for (const type of ['CHOICE', 'NAME', 'DOSE', 'TIME', 'PERSON'] as AnswerType[]) {
    assert.equal(answerBody(type, EMPTY_ANSWER), null)
    assert.notEqual(answerProblem(type, EMPTY_ANSWER), '')
  }
  assert.equal(answerBody('NAME', { ...filled, text: '   ' }), null)
  assert.equal(answerProblem('DOSE', { ...filled, unit: '' }), 'Choose a unit.')
})

test('an amount that cannot be read is left to the server', () => {
  assert.deepEqual(answerBody('DOSE', { ...filled, amount: 'half' }), {
    amount: 'half',
    unit: 'mg',
  })
})
