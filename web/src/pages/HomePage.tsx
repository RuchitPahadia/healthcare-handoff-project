import React, { useState } from 'react'
import { Link } from 'react-router-dom'
import { api } from '../api/client'
import { Button } from '../components/common/Button'
import { ErrorMessage } from '../components/common/ErrorMessage'
import { Layout } from '../components/common/Layout'
import { PageHeading } from '../components/common/PageHeading'
import { Due } from '../components/common/Tags'
import { HandoffRow, LockedRow, UnopenedTasksRow } from '../components/handoffs/HandoffRow'
import { InboxRow } from '../components/handoffs/Questions'
import { SessionRow } from '../components/shifts/SessionRow'
import { useAuth } from '../hooks/useAuth'
import { useNow } from '../hooks/useNow'
import { useReloadOnCheck } from '../hooks/useReloadOnCheck'
import { useResource } from '../hooks/useResource'
import { useRun } from '../hooks/useRun'
import type { MyTask } from '../types'
import { homeSummary, homeView, isQuiet, type HomeData } from '../utils/home'
import { personName } from '../utils/people'
import { canCreateRecords } from '../utils/permissions'
import { agoText } from '../utils/time'
import { buttonClass } from '../utils/ui'

const LIMIT = 100

async function load(): Promise<HomeData> {
  const urgent = { sort: 'urgent', limit: LIMIT } as const
  const [waiting, escalated, mine, tasks] = await Promise.all([
    api.listHandoffs({ ...urgent, role: 'receiver', status: ['PENDING_REVIEW'] }),
    api.listHandoffs({ ...urgent, status: ['ESCALATED'] }),
    api.listHandoffs({ ...urgent, role: 'sender', status: ['DRAFT', 'PENDING_REVIEW'] }),
    api.myTasks(),
  ])
  return { waiting, escalated, mine, tasks }
}

// On its own: if it fails, the rest of the page still comes.
const openShifts = () => api.listShiftSessions({ open: true, limit: 20 })

/** Where a list did not all come. */
const NotAll: React.FC<{ text: string; to: string; label: string }> = ({ text, to, label }) => (
  <p className="mt-1 text-sm text-muted">
    {text}{' '}
    <Link to={to} className="link inline-flex min-h-11 items-center">
      {label}
    </Link>
  </p>
)

const notAll = (total: number) => `Not all are listed here: there are ${total}.`

const Section: React.FC<{ title: string; children: React.ReactNode; after?: React.ReactNode }> = ({
  title,
  children,
  after,
}) => (
  <section aria-label={title} className="mt-7">
    <h2 className="mb-2 text-lg">{title}</h2>
    <ul className="rows">{children}</ul>
    {after}
  </section>
)

interface TaskRowProps {
  task: MyTask
  now: number
  workable: boolean
  disabled: boolean
  onDone: () => void
}

const TaskRow: React.FC<TaskRowProps> = ({ task, now, workable, disabled, onDone }) => (
  <li className="row grid items-center gap-x-5 gap-y-2 md:grid-cols-[minmax(0,1.4fr)_minmax(0,1fr)_10rem]">
    <div className="min-w-0 break-words">
      <h3>{task.title}</h3>
      <p>
        {task.may_open ? (
          <Link
            to={`/handoffs/${task.handoff_id}`}
            className="link inline-flex min-h-11 items-center"
          >
            {task.patient_name ?? 'Unknown patient'}
          </Link>
        ) : (
          (task.patient_name ?? 'Unknown patient')
        )}
      </p>
    </div>
    <p className="text-sm">
      <Due value={task.due_date} now={now} />
    </p>
    {workable && (
      <Button variant="secondary" disabled={disabled} onClick={onDone}>
        Mark done<span className="sr-only">: {task.title}</span>
      </Button>
    )}
  </li>
)

export const HomePage: React.FC = () => {
  useReloadOnCheck()
  const { user } = useAuth()
  const now = useNow()
  const { data, error, isLoading, reload } = useResource(load, { refresh: true })
  const { run, busy } = useRun(reload)
  const [failure, setFailure] = useState('')
  const shifts = useResource(openShifts, { refresh: true })
  const sessions = shifts.data?.items ?? []
  const view = data && homeView(data, user!, now)
  const summary = view && homeSummary(view)

  const markDone = async (task: MyTask) => {
    setFailure('')
    setFailure(
      await run(
        'task',
        () => api.updateItemStatus(task.handoff_id, task.id, 'COMPLETED', task.version),
        'Task marked done',
      ),
    )
  }

  return (
    <Layout title="Home" noPrint>
      <PageHeading>Needs you now</PageHeading>
      {summary && <p className="mt-1 text-muted">{summary}</p>}
      <div className="mt-4 space-y-3 empty:hidden">
        <ErrorMessage message={error} quiet={!!data} />
        <ErrorMessage message={failure} />
        {!data && !isLoading && (
          <Button variant="secondary" onClick={() => void reload()}>
            Try again
          </Button>
        )}
      </div>
      {!data && isLoading && <p className="mt-4">Loading...</p>}

      {view && isQuiet(view) && !shifts.isLoading && !sessions.length && (
        <div className="panel mt-7 space-y-3">
          <p>Nothing needs you right now.</p>
          <div className="flex flex-wrap items-center gap-4">
            <Link to="/handoffs" className="link inline-flex min-h-11 items-center">
              All handoffs
            </Link>
            {canCreateRecords(user!) && (
              <Link to="/handoffs/new" className={buttonClass('primary')}>
                New handoff
              </Link>
            )}
          </div>
        </div>
      )}

      {view && view.locked.length > 0 && (
        <Section title="Continue your check">
          {view.locked.map((entry) => (
            <LockedRow key={entry.check_id} entry={entry} />
          ))}
        </Section>
      )}

      {shifts.error && (
        <p className="mt-4 text-sm text-muted">The open shift handovers could not be loaded.</p>
      )}
      {sessions.length > 0 && (
        <Section
          title="Open shift handovers"
          after={
            (shifts.data?.total ?? 0) > sessions.length && (
              <NotAll
                text={notAll(shifts.data!.total)}
                to="/shifts"
                label="All shift handovers"
              />
            )
          }
        >
          {sessions.map((session) => (
            <SessionRow key={session.id} session={session} now={now} />
          ))}
        </Section>
      )}

      {view && view.questions.length > 0 && (
        <Section title="Questions for you">
          {view.questions.map((question) => (
            <InboxRow key={question.id} question={question} now={now} />
          ))}
        </Section>
      )}

      {view && view.waiting.length > 0 && (
        <Section
          title="Waiting for you to accept"
          after={
            view.more.waiting > 0 && (
              <NotAll
                text={notAll(view.more.waiting)}
                to="/handoffs?filter=waiting"
                label="All waiting for you"
              />
            )
          }
        >
          {view.waiting.map((handoff, index) => (
            <HandoffRow
              key={handoff.id}
              handoff={handoff}
              now={now}
              action={{ to: `/handoffs/${handoff.id}`, label: 'Read handoff', primary: !index }}
            />
          ))}
        </Section>
      )}

      {view && (view.escalated.length > 0 || view.more.escalated > 0) && (
        <Section
          title="Escalated"
          after={
            view.more.escalated > 0 && (
              <NotAll
                text={notAll(view.more.escalated)}
                to="/handoffs?filter=escalated"
                label="All escalated handoffs"
              />
            )
          }
        >
          {view.escalated.map((handoff) => (
            <HandoffRow
              key={handoff.id}
              handoff={handoff}
              now={now}
              action={{ to: `/handoffs/${handoff.id}`, label: 'Open handoff' }}
            />
          ))}
        </Section>
      )}

      {view && (view.tasks.length > 0 || view.unopened.length > 0) && (
        <Section
          title="Your tasks"
          after={
            <p className="mt-1">
              <Link to="/tasks" className="link inline-flex min-h-11 items-center">
                All my tasks
              </Link>
            </p>
          }
        >
          {view.unopened.map((entry) => (
            <UnopenedTasksRow key={entry.handoff_id} entry={entry} />
          ))}
          {view.tasks.map(({ task, workable }) => (
            <TaskRow
              key={task.id}
              task={task}
              now={now}
              workable={workable}
              disabled={!!busy}
              onDone={() => void markDone(task)}
            />
          ))}
        </Section>
      )}

      {view && view.returned.length > 0 && (
        <Section title="Returned to you">
          {view.returned.map((handoff) => (
            <HandoffRow
              key={handoff.id}
              handoff={handoff}
              now={now}
              action={{ to: `/handoffs/${handoff.id}`, label: 'Edit draft' }}
            />
          ))}
        </Section>
      )}

      {view && view.sent.length > 0 && (
        <Section
          title="Sent, not accepted yet"
          after={
            view.more.mine > 0 && (
              <NotAll
                text="Not all are listed here."
                to="/handoffs?filter=sent"
                label="All sent by me"
              />
            )
          }
        >
          {view.sent.map((handoff) => (
            <HandoffRow
              key={handoff.id}
              handoff={handoff}
              now={now}
              action={{ to: `/handoffs/${handoff.id}`, label: 'Open handoff' }}
              extra={
                <>
                  <p title={handoff.assigned_to_email ?? undefined}>
                    Waiting for {personName(handoff.assigned_to_name)}
                  </p>
                  {handoff.sent_at && (
                    <p className="text-muted">Sent {agoText(handoff.sent_at, now)}</p>
                  )}
                </>
              }
            />
          ))}
        </Section>
      )}

      {view && view.drafts.length > 0 && (
        <Section title="Your drafts">
          {view.drafts.map((handoff) => (
            <HandoffRow
              key={handoff.id}
              handoff={handoff}
              now={now}
              action={{ to: `/handoffs/${handoff.id}`, label: 'Edit draft' }}
            />
          ))}
        </Section>
      )}

      {/* Outside the sections: every row that came may have been a sent one. */}
      {view && view.more.mine > 0 && (
        <NotAll
          text="Some of your drafts may not be listed here."
          to="/handoffs"
          label="All handoffs"
        />
      )}
    </Layout>
  )
}
