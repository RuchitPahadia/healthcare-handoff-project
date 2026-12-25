// A handoff of the study: what to do with it, the handoff itself, and accepting it.
import React, { useState } from 'react'
import { Button } from '../components/common/Button'
import { ErrorMessage } from '../components/common/ErrorMessage'
import { Severity } from '../components/common/Tags'
import { HandoffContent } from '../components/handoffs/HandoffContent'
import { OverrideButton } from '../components/handoffs/OverrideButton'
import { useNow } from '../hooks/useNow'
import type { HandoffItem } from '../types'
import { formatDateTime, ITEM_STATUS_LABELS, ITEM_TYPE_LABELS } from '../utils/format'
import { personName } from '../utils/people'
import { ageText } from '../utils/time'
import { study, type Condition, type Screen } from './api'
import { Frame, StepTitle } from './Frame'
import { useStep } from './useStep'

const WHAT_TO_DO: Record<Condition, string> = {
  N: 'Read the handoff. When you are ready, choose "Accept".',
  C: 'Read the handoff. Then start the check: the handoff is hidden, and you answer a few short questions about it. When you have passed, choose "Accept".',
  R: 'Read the handoff. Then say it back aloud to the person beside you, in your own words. You may look at it while you speak. They tick "Said back", and you choose "Accept".',
}

const nameOf = (now: { practice: boolean; number: number; of: number }) =>
  now.practice ? 'Practice handoff' : `Handoff ${now.number} of ${now.of}`

export const Ready: React.FC<{ now: Screen<'READY'> }> = ({ now }) => {
  const { send, busy, error } = useStep()
  return (
    <Frame title={nameOf(now)} place={now}>
      <StepTitle>{nameOf(now)}</StepTitle>
      <div className="space-y-4">
        {now.practice && <p>This one is for practice. It is not scored.</p>}
        <p className="text-lg">{WHAT_TO_DO[now.condition]}</p>
        <p className="text-muted">
          Take the time you need. The time from opening to accepting is recorded. You cannot go
          back to a handoff later.
        </p>
        <ErrorMessage message={error} />
        <Button disabled={busy} onClick={() => void send(() => study.open(now.step))}>
          Open the handoff
        </Button>
      </div>
    </Frame>
  )
}

/** A task in the words of the app's own page: the check asks in the same ones. */
const Task: React.FC<{ item: HandoffItem }> = ({ item }) => (
  <li className="py-3 break-words first:pt-0 last:pb-0">
    <h3 className="text-base">{item.title}</h3>
    {item.description && <p>{item.description}</p>}
    <p className="text-sm">
      {ITEM_TYPE_LABELS[item.item_type]}.{' '}
      {item.due_date ? `Due ${formatDateTime(item.due_date)}` : 'No due date'}. Progress:{' '}
      {ITEM_STATUS_LABELS[item.status]}.
    </p>
    <p className="text-sm">
      Owner: <strong>{personName(item.owner_name)}</strong>
    </p>
  </li>
)

export const Read: React.FC<{ now: Screen<'READ'> }> = ({ now }) => {
  const { send, busy, error } = useStep()
  const [saidBack, setSaidBack] = useState(false)
  const clock = useNow()
  const { handoff, items, patient } = now.shown
  const left = now.attempts_left

  return (
    <Frame title={nameOf(now)} place={now} wide>
      <StepTitle>{nameOf(now)}</StepTitle>
      <div className="mb-4 flex flex-wrap items-center gap-x-5 gap-y-1.5">
        <Severity value={handoff.illness_severity} />
        <p className="text-xl font-semibold break-words">{patient.name}</p>
        <p>
          {ageText(patient.date_of_birth, clock)}, MRN {patient.mrn}
        </p>
      </div>
      <HandoffContent
        handoff={handoff}
        items={items}
        history={false}
        tasks={
          <section aria-labelledby="tasks-title" className="border-t border-line py-5">
            <h2 id="tasks-title" className="mb-2 text-lg">
              Tasks
            </h2>
            <ul className="divide-y divide-line">
              {items.map((item) => (
                <Task key={item.id} item={item} />
              ))}
            </ul>
          </section>
        }
      />
      <div className="mt-5 space-y-4">
        <ErrorMessage message={error} />
        {now.condition === 'C' ? (
          <>
            {left === 0 ? (
              <p>No attempts are left. Use the emergency override to accept.</p>
            ) : (
              <p>The handoff is hidden during the check. Attempts left: {left}.</p>
            )}
            <div className="flex flex-wrap gap-3">
              {left !== 0 && (
                <Button
                  disabled={busy}
                  // A full page load, as in the app: nothing of the handoff stays in memory.
                  onClick={() =>
                    void send(
                      () => study.startCheck(now.step),
                      () => window.location.replace('/study/check'),
                    )
                  }
                >
                  Start the check
                </Button>
              )}
              <OverrideButton
                disabled={busy}
                onSubmit={(reason) => send(() => study.override(now.step, reason))}
              />
            </div>
          </>
        ) : (
          <>
            {now.condition === 'R' && (
              <label className="flex min-h-11 cursor-pointer items-center gap-3 text-lg">
                <input
                  type="checkbox"
                  autoComplete="off"
                  className="size-5 shrink-0 accent-accent"
                  checked={saidBack}
                  onChange={(e) => setSaidBack(e.target.checked)}
                />
                Said back (the person beside you ticks this)
              </label>
            )}
            <Button
              disabled={busy}
              onClick={() => void send(() => study.accept(now.step, saidBack))}
            >
              Accept
            </Button>
          </>
        )}
      </div>
    </Frame>
  )
}

/** After passing. The handoff is not shown again: only here would it be read once more. */
export const Accept: React.FC<{ now: Screen<'ACCEPT'> }> = ({ now }) => {
  const { send, busy, error } = useStep()
  return (
    <Frame title={nameOf(now)} place={now}>
      <StepTitle>Check passed</StepTitle>
      <div className="space-y-4">
        <p className="text-lg">You have not accepted yet. Choose "Accept" to take the handoff.</p>
        <ErrorMessage message={error} />
        <Button disabled={busy} onClick={() => void send(() => study.accept(now.step))}>
          Accept
        </Button>
      </div>
    </Frame>
  )
}
