import assert from 'node:assert/strict'
import { test } from 'node:test'
import type { Handoff, User } from '../src/types/index.ts'
import {
  canCreateRecords,
  canStartShift,
  handoffPermissions,
  ownWardOnly,
  seesShifts,
} from '../src/utils/permissions.ts'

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

const who = (role: User['role'], ward?: User['ward']) => ({ role, ward })
const WARD = { id: 'w', name: 'Ward 4' }

test('a nurse or intern needs a ward to create, and is kept to it', () => {
  for (const role of ['nurse', 'intern'] as const) {
    assert.equal(canCreateRecords(who(role)), false)
    assert.equal(canCreateRecords(who(role, null)), false)
    assert.equal(canCreateRecords(who(role, WARD)), true)
    assert.equal(ownWardOnly(who(role, WARD)), true)
  }
  for (const role of ['doctor', 'admin'] as const) {
    assert.equal(canCreateRecords(who(role)), true)
    assert.equal(ownWardOnly(who(role)), false)
  }
})

test('a shift handover needs a ward, whatever the role; an admin may look', () => {
  assert.equal(canStartShift(who('doctor')), false)
  assert.equal(canStartShift(who('admin')), false)
  assert.equal(canStartShift(who('nurse', WARD)), true)
  assert.equal(seesShifts(who('admin')), true)
  assert.equal(seesShifts(who('doctor')), false)
})
