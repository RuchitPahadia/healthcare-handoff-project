import assert from 'node:assert/strict'
import { test } from 'node:test'
import type { Handoff, HandoffEntry, MyTask } from '../src/types/index.ts'
import { groupTasks, homeSummary, homeView, isQuiet, type HomeData } from '../src/utils/home.ts'

const now = new Date(2026, 11, 24, 12, 0).getTime()
const at = (day: number, hour: number) => new Date(2026, 11, day, hour, 0).toISOString()
const me = { id: 'me', role: 'doctor' as const }

const handoff = (id: string, rest: Partial<Handoff> = {}) =>
  ({
    id, status: 'PENDING_REVIEW', illness_severity: null, follow_up_deadline: null,
    created_by: 's', assigned_to: 'r', responsible_id: 's', created_at: at(24, 8), ...rest,
  }) as Handoff

const task = (id: string, due: string | null, rest: Partial<MyTask> = {}) =>
  ({ id, handoff_id: 'h', status: 'OPEN', due_date: due, ...rest }) as MyTask

const locked = (id: string) =>
  ({ id, locked: true, check_id: `c-${id}`, patient_name: 'P', status: 'PENDING_REVIEW' }) as const

const data = (rest: Partial<HomeData> = {}): HomeData => ({
  pending: [], escalated: [], drafts: [], tasks: { owned: [], proposed: [] }, ...rest,
})

test('the home page picks what needs me', () => {
  const view = homeView(
    data({
      pending: [
        handoff('to me, stable', { assigned_to: 'me', illness_severity: 'STABLE' }),
        handoff('to me, unstable', { assigned_to: 'me', illness_severity: 'UNSTABLE' }),
        handoff('from me', { created_by: 'me' }),
      ],
      drafts: [
        handoff('draft', { status: 'DRAFT', created_by: 'me' }),
        handoff('back', {
          status: 'DRAFT', created_by: 'me',
          returned: { reason: 'x', at: at(24, 9), by_email: null, by_name: null },
        }),
      ],
      tasks: {
        owned: [
          task('tonight', at(24, 23)),
          task('overdue', at(24, 11)),
          task('tomorrow', at(25, 9)),
          task('no date', null),
          task('not yet', at(24, 13), { handoff_id: 'from me' }),
        ],
        proposed: [],
      },
    }),
    me,
    now,
  )
  const ids = (list: { id: string }[]) => list.map((h) => h.id)
  assert.deepEqual(ids(view.waiting), ['to me, unstable', 'to me, stable'])
  assert.deepEqual(ids(view.sent), ['from me'])
  assert.deepEqual(ids(view.returned), ['back'])
  assert.deepEqual(ids(view.drafts), ['draft'])
  assert.deepEqual(
    view.tasks.map((t) => [t.task.id, t.overdue, t.workable]),
    [['overdue', true, true], ['not yet', false, false], ['tonight', false, true]],
  )
  assert.equal(
    homeSummary(view),
    'One unstable patient is waiting for you, and one task is overdue.',
  )
})

test('the sentence counts handoffs when none is unstable', () => {
  const pending = ['a', 'b', 'c'].map((id) => handoff(id, { assigned_to: 'me' }))
  assert.equal(homeSummary(homeView(data({ pending }), me, now)), '3 handoffs are waiting for you.')
  assert.equal(homeSummary(homeView(data(), me, now)), '')
})

test('locked entries are shown once and never change the sentence', () => {
  const open = data({ pending: [handoff('a', { assigned_to: 'me' })] })
  const hidden: HandoffEntry[] = [locked('x'), locked('y')]
  const withLocked = homeView(
    data({
      pending: [...(open.pending as Handoff[]), ...hidden],
      escalated: [locked('x')],
      tasks: { owned: [locked('x')], proposed: [locked('y')] },
    }),
    me,
    now,
  )
  assert.deepEqual(withLocked.locked.map((e) => e.id), ['x', 'y'])
  assert.equal(homeSummary(withLocked), homeSummary(homeView(open, me, now)))

  const only = homeView(data({ pending: hidden }), me, now)
  assert.equal(homeSummary(only), '')
  assert.equal(isQuiet(only), false)
  assert.equal(isQuiet(homeView(data(), me, now)), true)
})

test("an admin who is not involved sees only other people's escalations", () => {
  const other = data({
    pending: [handoff('p')],
    escalated: [handoff('e', { status: 'ESCALATED' })],
    drafts: [
      handoff('d', { status: 'DRAFT' }),
      handoff('back', {
        status: 'DRAFT', returned: { reason: 'x', at: at(24, 9), by_email: null, by_name: null },
      }),
    ],
  })
  const view = homeView(other, { id: 'me', role: 'admin' }, now)
  assert.deepEqual(view.escalated.map((h) => h.id), ['e'])
  assert.deepEqual([view.waiting, view.sent, view.returned, view.drafts], [[], [], [], []])
  assert.deepEqual(homeView(other, me, now).escalated, [])
})

test('tasks are grouped by when they are due', () => {
  const groups = groupTasks(
    {
      owned: [
        locked('x'),
        task('later', at(25, 0)),
        task('none', null),
        task('today', at(24, 23)),
        task('late', at(24, 11)),
      ],
      proposed: [locked('x'), task('offer', null)],
    },
    now,
  )
  const ids = (list: { id: string }[]) => list.map((t) => t.id)
  assert.deepEqual(
    Object.values(groups).map(ids),
    [['x'], ['offer'], ['late'], ['today'], ['later'], ['none']],
  )
})
