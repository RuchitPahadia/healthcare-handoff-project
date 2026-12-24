import assert from 'node:assert/strict'
import { test } from 'node:test'
import type { Handoff, User } from '../src/types/index.ts'
import { handoffPermissions } from '../src/utils/permissions.ts'

const may = (user: string, status: Handoff['status'], role: User['role'] = 'doctor') =>
  handoffPermissions(
    { created_by: 's', assigned_to: 'r', responsible_id: 'h', status } as Handoff,
    { id: user, role } as User,
  ).ask

test('only the receiver and the responsible person may ask the sender', () => {
  assert.equal(may('r', 'PENDING_REVIEW'), true)
  assert.equal(may('h', 'COMPLETED'), true)
  assert.equal(may('s', 'PENDING_REVIEW'), false)
  assert.equal(may('x', 'PENDING_REVIEW', 'admin'), false)
  assert.equal(may('r', 'DRAFT'), false)
})
