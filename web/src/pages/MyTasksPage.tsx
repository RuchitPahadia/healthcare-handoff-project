import React from 'react'
import { Link } from 'react-router-dom'
import { api } from '../api/client'
import { Button } from '../components/common/Button'
import { ErrorMessage } from '../components/common/ErrorMessage'
import { Layout } from '../components/common/Layout'
import { PageHeading } from '../components/common/PageHeading'
import { LockedRow, UnopenedTasksRow } from '../components/handoffs/HandoffRow'
import { InboxRow } from '../components/handoffs/Questions'
import { TaskCard } from '../components/handoffs/TaskCard'
import { useAuth } from '../hooks/useAuth'
import { useReloadOnCheck } from '../hooks/useReloadOnCheck'
import { useResource } from '../hooks/useResource'
import { useRun } from '../hooks/useRun'
import type { MyTask } from '../types'
import { groupTasks } from '../utils/home'

// Grouped by the time of loading, not by a running clock: a task that moved to another
// section on its own would take a half-written answer with it.
async function load() {
  return { tasks: await api.myTasks(), loadedAt: Date.now() }
}

const Section: React.FC<{ title: string; intro?: string; children: React.ReactNode }> = ({
  title,
  intro,
  children,
}) => (
  <section aria-label={title}>
    <h2 className="mb-2 text-lg">{title}</h2>
    {intro && <p className="mb-2 text-muted">{intro}</p>}
    <ul className="rows">{children}</ul>
  </section>
)

export const MyTasksPage: React.FC = () => {
  useReloadOnCheck()
  const { user } = useAuth()
  // No refresh on a timer: forms are open here.
  const { data, error, isLoading, reload } = useResource(load)
  const { run, busy } = useRun(reload)
  const groups = data && groupTasks(data.tasks, data.loadedAt)
  const own = groups
    ? ([
        ['Overdue', groups.overdue],
        ['Due today', groups.today],
        ['Later', groups.later],
        ['No date', groups.noDate],
      ] as const).filter(([, tasks]) => tasks.length > 0)
    : []
  const questions = data?.tasks.questions ?? []
  const nothing =
    groups &&
    !own.length &&
    !groups.locked.length &&
    !groups.unopened.length &&
    !groups.offered.length &&
    !questions.length

  const card = (task: MyTask) => (
    <TaskCard
      key={task.id}
      handoffId={task.handoff_id}
      handoff={{ status: task.handoff_status, assigned_to: task.handoff_assigned_to }}
      item={task}
      user={user!}
      disabled={!!busy}
      run={run}
    >
      <p className="text-sm">
        Patient:{' '}
        {task.may_open ? (
          <Link to={`/handoffs/${task.handoff_id}`} className="link">
            {task.patient_name ?? 'Unknown'}
          </Link>
        ) : (
          (task.patient_name ?? 'Unknown')
        )}
      </p>
    </TaskCard>
  )

  return (
    <Layout title="My tasks" noPrint>
      <div className="space-y-7">
        <div>
          <PageHeading>My tasks</PageHeading>
          <p className="mt-1 text-muted">
            A task offered to you is listed here once you have opened its handoff.
          </p>
        </div>
        <ErrorMessage message={error} quiet={!!data} />
        {!data && !isLoading && (
          <Button variant="secondary" onClick={() => void reload()}>
            Try again
          </Button>
        )}
        {!data && isLoading && <p>Loading...</p>}
        {nothing && <p>You have no open tasks here.</p>}

        {groups && groups.locked.length > 0 && (
          <Section title="Continue your check">
            {groups.locked.map((entry) => (
              <LockedRow key={entry.check_id} entry={entry} />
            ))}
          </Section>
        )}
        {data && questions.length > 0 && (
          <Section title="Questions for you">
            {questions.map((question) => (
              <InboxRow key={question.id} question={question} now={data.loadedAt} />
            ))}
          </Section>
        )}
        {groups && groups.unopened.length > 0 && (
          <Section title="Read the handoff first">
            {groups.unopened.map((entry) => (
              <UnopenedTasksRow key={entry.handoff_id} entry={entry} />
            ))}
          </Section>
        )}
        {groups && groups.offered.length > 0 && (
          <Section
            title="Offered to you"
            intro="Not yours until you accept, and, during review, until you accept the handoff."
          >
            {groups.offered.map(card)}
          </Section>
        )}
        {own.map(([title, tasks], index) => (
          <Section
            key={title}
            title={title}
            intro={
              index === 0
                ? 'Open tasks you own. One you proposed to someone stays yours until they take it.'
                : undefined
            }
          >
            {tasks.map(card)}
          </Section>
        ))}
      </div>
    </Layout>
  )
}
