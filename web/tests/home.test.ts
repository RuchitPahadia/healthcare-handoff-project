import assert from 'node:assert/strict'
import { test } from 'node:test'
import type {
  Handoff,
  HandoffList,
  InboxQuestion,
  LockedHandoff,
  MyTask,
} from '../src/types/index.ts'
import {
  groupTasks,
  homeSummary,
  homeView,
  isQuiet,
  lockedChecks,
  type HomeData,
} from '../src/utils/home.ts'

const now = new Date(2026, 11, 24, 12, 0).getTime()
const at = (day: number, hour: number) => new Date(2026, 11, day, hour, 0).toISOString()
const me = { id: 'me', role: 'doctor' as const }

const handoff = (id: string, rest: Partial<Handoff> = {}) =>
  ({
    id, status: 'PENDING_REVIEW', illness_severity: null, follow_up_deadline: null,
    created_by: 's', assigned_to: 'r', responsible_id: 's', created_at: at(24, 8), ...rest,
  }) as Handoff

const task = (id: string, due: string | null, rest: Partial<MyTask> = {}) =>
  ({
    id, handoff_id: 'h', handoff_status: 'ACCEPTED', status: 'OPEN', due_date: due, ...rest,
  }) as MyTask

const locked = (id: string) =>
  ({ id, locked: true, check_id: `c-${id}`, patient_name: 'P', status: 'PENDING_REVIEW' }) as const

const list = (
  items: Handoff[] = [],
  locked: LockedHandoff[] = [],
  total = items.length,
): HandoffList => ({ total, limit: 100, offset: 0, items, locked })

const data = (rest: Partial<HomeData> = {}): HomeData => ({
  waiting: list(), escalated: list(), mine: list(), tasks: { owned: [], proposed: [], questions: [] }, ...rest,
})

test('the home page picks what needs me', () => {
  const view = homeView(
    data({
      waiting: list([
        handoff('to me, stable', { assigned_to: 'me', illness_severity: 'STABLE' }),
        handoff('to me, unstable', { assigned_to: 'me', illness_severity: 'UNSTABLE' }),
      ]),
      mine: list([
        handoff('from me', { created_by: 'me' }),
        handoff('draft', { status: 'DRAFT', created_by: 'me' }),
        handoff('back', {
          status: 'DRAFT', created_by: 'me',
          returned: { reason: 'x', at: at(24, 9), by_email: null, by_name: null },
        }),
      ]),
      tasks: {
        owned: [
          task('tonight', at(24, 23)),
          task('overdue', at(24, 11)),
          task('tomorrow', at(25, 9)),
          task('no date', null),
          task('not yet', at(24, 13), { handoff_status: 'PENDING_REVIEW' }),
        ],
        proposed: [],
        questions: [],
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
  const waiting = list(['a', 'b', 'c'].map((id) => handoff(id, { assigned_to: 'me' })))
  assert.equal(homeSummary(homeView(data({ waiting }), me, now)), '3 handoffs are waiting for you.')
  assert.equal(homeSummary(homeView(data(), me, now)), '')
})

test('a list that was cut off never makes the sentence state a wrong number', () => {
  const sick = (id: string) => handoff(id, { illness_severity: 'UNSTABLE' })
  const calm = handoff('calm', { illness_severity: 'STABLE' })
  const sentence = (rest: Partial<HomeData>) => homeSummary(homeView(data(rest), me, now))

  // All that came are unstable, so there may be more of them.
  assert.equal(
    sentence({ waiting: list([sick('a'), sick('b')], [], 130) }),
    'At least 2 unstable patients are waiting for you.',
  )
  // The most urgent come first: a stable one shows that every unstable one came.
  assert.equal(
    sentence({ waiting: list([sick('a'), calm], [], 130) }),
    'One unstable patient is waiting for you.',
  )
  assert.equal(sentence({ waiting: list([calm], [], 130) }), '130 handoffs are waiting for you.')
  const mine = handoff('e', { status: 'ESCALATED', created_by: 'me' })
  assert.equal(
    sentence({ escalated: list([mine], [], 130) }),
    'At least one handoff is escalated.',
  )
  const view = homeView(data({ escalated: list([handoff('other')], [], 130) }), me, now)
  assert.equal(homeSummary(view), '')
  assert.equal(view.more.escalated, 130)
  assert.equal(isQuiet(view), false)
})

test('locked entries are shown once and never change the sentence', () => {
  const items = [handoff('a', { assigned_to: 'me' })]
  const hidden = [locked('x'), locked('y')]
  const withLocked = homeView(
    data({
      waiting: list(items, hidden),
      escalated: list([], hidden),
      mine: list([], hidden),
      tasks: { owned: [locked('x')], proposed: [locked('y')], questions: [] },
    }),
    me,
    now,
  )
  assert.deepEqual(withLocked.locked.map((e) => e.id), ['x', 'y'])
  assert.equal(
    homeSummary(withLocked),
    homeSummary(homeView(data({ waiting: list(items) }), me, now)),
  )

  const only = homeView(data({ waiting: list([], hidden) }), me, now)
  assert.equal(homeSummary(only), '')
  assert.equal(isQuiet(only), false)
  assert.equal(isQuiet(homeView(data(), me, now)), true)
})

test('handoffs hidden by one check make one row, with how many there are', () => {
  const same = (id: string) => ({ ...locked(id), check_id: 'c' })
  // "a" is named by two lists and counted once.
  const rows = lockedChecks([same('a'), locked('x'), same('b'), same('a')])
  assert.deepEqual(
    rows.map((row) => [row.check_id, row.handoffs]),
    [['c', 2], ['c-x', 1]],
  )
})

test('a question to me is listed, counted and ends the quiet', () => {
  const question = (id: string): InboxQuestion => ({
    id, handoff_id: 'h', patient_name: 'P', about: null, text: 'Why?',
    asked_by_name: 'R', asked_at: at(24, 9),
  })
  const asked = (...ids: string[]) =>
    homeView(data({ tasks: { owned: [], proposed: [], questions: ids.map(question) } }), me, now)
  assert.deepEqual(asked('a', 'b').questions.map((q) => q.id), ['a', 'b'])
  assert.equal(homeSummary(asked('a')), 'One question is waiting for your answer.')
  assert.equal(homeSummary(asked('a', 'b')), '2 questions are waiting for your answer.')
  assert.equal(isQuiet(asked('a')), false)
})

test("an admin who is not involved sees only other people's escalations", () => {
  const other = data({ escalated: list([handoff('e', { status: 'ESCALATED' })]) })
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
      questions: [],
    },
    now,
  )
  const ids = (list: { id: string }[]) => list.map((t) => t.id)
  assert.deepEqual(
    Object.values(groups).map(ids),
    // the empty one: tasks in handoffs that have to be opened first
    [['x'], ['offer'], [], ['late'], ['today'], ['later'], ['none']],
  )
})

test('a task in a handoff that is not opened yet is one row, and is never lost', () => {
  const unopened = (id: string, handoff_id: string) => ({
    id, handoff_id, patient_name: 'Asha Rao', handoff_status: 'PENDING_REVIEW', unopened: true as const,
  })
  const tasks = {
    owned: [unopened('t1', 'h1'), unopened('t2', 'h1'), unopened('t3', 'h2')],
    proposed: [],
    questions: [],
  }
  const view = homeView(data({ tasks }), me, now)
  assert.deepEqual(view.unopened.map((e) => [e.handoff_id, e.tasks]), [['h1', 2], ['h2', 1]])
  assert.equal(isQuiet(view), false)
  assert.equal(homeSummary(view), '')
  assert.deepEqual(groupTasks(tasks, now).unopened.map((e) => e.tasks), [2, 1])
})
