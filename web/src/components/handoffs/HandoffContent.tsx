import React from 'react'
import { useNow } from '../../hooks/useNow'
import type { Fact, Handoff, HandoffItem } from '../../types'
import { fieldLabel } from '../../utils/findings'
import {
  ACTION_LABELS,
  ALLERGY_SEVERITY_LABELS,
  ALLERGY_STATUS_LABELS,
  formatDateTime,
  NOT_RECORDED,
  PRIORITY_LABELS,
  SEVERITY_LABELS,
} from '../../utils/format'
import { Due } from '../common/Tags'
import { HistoryList } from './HistoryList'

// The receiver check asks about this page. Labels and dates are written the way the
// check writes them, and what the sender typed is shown unchanged.

const Section: React.FC<{ id: string; title: string; children: React.ReactNode }> = ({
  id,
  title,
  children,
}) => (
  <section
    id={id}
    aria-labelledby={`${id}-title`}
    className="border-line py-5 not-first:border-t first:pt-0 last:pb-0 print:py-2"
  >
    <h2 id={`${id}-title`} className="mb-2 text-lg">
      {title}
    </h2>
    {children}
  </section>
)

const None = () => <p className="text-muted">None listed</p>

type Of<K extends Fact['kind']> = Extract<Fact, { kind: K }>

type Ask = (fact: Fact, name: string) => React.ReactNode

const Allergy: React.FC<{ fact: Of<'ALLERGY'>; ask?: React.ReactNode }> = ({
  fact: { payload },
  ask,
}) => (
  <li>
    <strong>{payload.substance}</strong>
    {payload.reaction && `, reaction: ${payload.reaction}`}, severity:{' '}
    {payload.severity ? ALLERGY_SEVERITY_LABELS[payload.severity] : NOT_RECORDED}
    {ask}
  </li>
)

const Medication: React.FC<{ fact: Of<'MEDICATION'>; ask?: React.ReactNode }> = ({
  fact: { payload },
  ask,
}) => (
  <li className="grid gap-x-4 py-2 first:pt-0 last:pb-0 sm:grid-cols-[8rem_minmax(0,3fr)_minmax(0,2fr)]">
    <strong>{ACTION_LABELS[payload.action]}</strong>
    <span className="break-words">
      <strong>{payload.drug}</strong>
      {[payload.dose, payload.route, payload.frequency].filter(Boolean).map((part) => `, ${part}`)}
    </span>
    {payload.reason && <span className="break-words text-muted">Reason: {payload.reason}</span>}
    {ask && <div className="sm:col-span-3">{ask}</div>}
  </li>
)

const Contingency: React.FC<{ fact: Of<'CONTINGENCY'>; ask?: React.ReactNode }> = ({
  fact: { payload },
  ask,
}) => (
  <li className="grid grid-cols-[auto_minmax(0,1fr)] gap-x-3 gap-y-1 py-2 break-words first:pt-0 last:pb-0">
    <strong>If</strong>
    <span>{payload.condition}</span>
    <strong>Then</strong>
    <span>{payload.action}</span>
    {ask && <div className="col-span-2">{ask}</div>}
  </li>
)

interface HandoffContentProps {
  handoff: Handoff
  items: HandoffItem[]
  /** The tasks, shown between the plan and the notes. */
  tasks: React.ReactNode
  /** The way to ask the sender about one fact, for those who may. */
  ask?: Ask
  /** Off in the study, where nothing has happened to the handoff but its sending. */
  history?: boolean
}

export const HandoffContent: React.FC<HandoffContentProps> = ({
  handoff,
  items,
  tasks,
  ask,
  history = true,
}) => {
  const now = useNow()
  const of = <K extends Fact['kind']>(kind: K) =>
    handoff.facts.filter((f): f is Of<K> => f.kind === kind)
  const allergies = of('ALLERGY')
  const medications = of('MEDICATION')
  const plans = of('CONTINGENCY')
  const notes = [
    ['Notes on pending tests', handoff.pending_tests],
    ['Notes on medication changes', handoff.medication_changes],
    ['Additional notes', handoff.additional_notes],
  ].filter(([, text]) => text)
  const active = handoff.status !== 'COMPLETED'

  return (
    <div className="panel print:border-0 print:p-0">
      <Section id="summary" title="Summary">
        <p className="break-words whitespace-pre-line">
          {handoff.diagnosis_summary || <span className="text-muted">No summary yet</span>}
        </p>
        <dl className="mt-4 flex flex-wrap gap-x-8 gap-y-3">
          <div>
            <dt className="text-sm text-muted">Follow-up deadline</dt>
            <dd className="font-semibold">
              {handoff.follow_up_deadline
                ? formatDateTime(handoff.follow_up_deadline)
                : NOT_RECORDED}
            </dd>
            {active && handoff.follow_up_deadline && (
              <dd className="text-sm empty:hidden print:hidden">
                <Due value={handoff.follow_up_deadline} now={now} beside />
              </dd>
            )}
          </div>
          <div>
            <dt className="text-sm text-muted">Illness severity</dt>
            <dd className="font-semibold">
              {handoff.illness_severity ? SEVERITY_LABELS[handoff.illness_severity] : NOT_RECORDED}
            </dd>
          </div>
          <div>
            <dt className="text-sm text-muted">Priority</dt>
            <dd className="font-semibold">{PRIORITY_LABELS[handoff.priority]}</dd>
          </div>
        </dl>
      </Section>

      <Section id="allergies" title="Allergies">
        <p>{ALLERGY_STATUS_LABELS[handoff.allergy_status]}</p>
        {allergies.length > 0 && (
          <ul className="mt-2 space-y-1 break-words">
            {allergies.map((fact) => (
              <Allergy key={fact.id} fact={fact} ask={ask?.(fact, fact.payload.substance)} />
            ))}
          </ul>
        )}
      </Section>

      <Section id="medications" title="Medication changes">
        {medications.length === 0 ? (
          <None />
        ) : (
          <ul className="divide-y divide-line">
            {medications.map((fact) => (
              <Medication key={fact.id} fact={fact} ask={ask?.(fact, fact.payload.drug)} />
            ))}
          </ul>
        )}
      </Section>

      <Section id="contingency" title="Contingency plan">
        {plans.length === 0 ? (
          <None />
        ) : (
          <ul className="divide-y divide-line">
            {plans.map((fact) => (
              <Contingency key={fact.id} fact={fact} ask={ask?.(fact, fact.payload.condition)} />
            ))}
          </ul>
        )}
      </Section>

      {tasks}

      {notes.length > 0 && (
        <Section id="notes" title="Notes">
          <dl className="space-y-3">
            {notes.map(([title, text]) => (
              <div key={title}>
                <dt className="text-sm text-muted">{title}</dt>
                <dd className="break-words whitespace-pre-line">{text}</dd>
              </div>
            ))}
          </dl>
        </Section>
      )}

      {handoff.acknowledged_warnings.length > 0 && (
        <Section id="warnings" title="Sent with these warnings">
          <ul className="space-y-2 break-words">
            {handoff.acknowledged_warnings.map((w) => (
              <li key={`${w.code}|${w.field}`}>
                <strong>{fieldLabel(w.field, handoff.facts, items)}</strong>
                {`, ${w.code.replace(/_/g, ' ').toLowerCase()}. The sender's reason: ${w.reason}`}
              </li>
            ))}
          </ul>
        </Section>
      )}

      {history && (
        <Section id="history" title="History">
          <HistoryList handoff={handoff} />
        </Section>
      )}
    </div>
  )
}
