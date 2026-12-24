import React, { useEffect, useRef, useState } from 'react'
import { Check } from 'lucide-react'
import { api } from '../../api/client'
import { useNow } from '../../hooks/useNow'
import type { Decision, Handoff, HandoffItem, ItemStatus, User } from '../../types'
import { formatDateTime, ITEM_STATUS_LABELS, ITEM_TYPE_LABELS } from '../../utils/format'
import { personName } from '../../utils/people'
import { itemPermissions } from '../../utils/permissions'
import { Button } from '../common/Button'
import { ErrorMessage } from '../common/ErrorMessage'
import { Field } from '../common/Field'
import { Due } from '../common/Tags'
import { NoteForm } from './NoteForm'
import { ReassignForm } from './ReassignForm'

/** Run one write. Resolves to the error to show, or '' on success. */
export type Run = (name: string, request: () => Promise<unknown>, success: string) => Promise<string>

/** Declining or asking needs a note, so these two open a form first. */
const WITH_NOTE = {
  QUERY: { button: 'Query', label: 'Your question to the owner', submit: 'Send the question' },
  DECLINE: { button: 'Decline', label: 'Reason for declining', submit: 'Decline the task' },
} as const

const DecisionButtons: React.FC<{
  item: HandoffItem
  held: boolean
  disabled: boolean
  onSave: (decision: Decision, note?: string) => Promise<string>
}> = ({ item, held, disabled, onSave }) => {
  const [asking, setAsking] = useState<keyof typeof WITH_NOTE | null>(null)
  const [error, setError] = useState('')
  const form = useRef<HTMLDivElement>(null)
  const recorded = item.pending_decision

  useEffect(() => {
    if (asking) form.current?.querySelector('textarea')?.focus()
  }, [asking])

  const accept = async () => {
    setAsking(null)
    setError('')
    setError(await onSave('ACCEPT'))
  }

  const look = (decision: Decision) =>
    recorded === decision ? 'border-accent! ring-1 ring-accent' : ''

  return (
    <div className="space-y-3 print:hidden">
      <div role="group" aria-label={`Your decision on "${item.title}"`} className="flex flex-wrap gap-2">
        <Button
          variant="secondary"
          className={`flex-1 sm:flex-none ${look('ACCEPT')}`}
          aria-pressed={recorded === 'ACCEPT'}
          disabled={disabled}
          onClick={() => void accept()}
        >
          {recorded === 'ACCEPT' && <Check size={18} aria-hidden="true" />}
          Accept
        </Button>
        {(['QUERY', 'DECLINE'] as const).map((decision) => (
          <Button
            key={decision}
            variant="secondary"
            className={`flex-1 sm:flex-none ${look(decision)}`}
            aria-pressed={recorded === decision}
            aria-expanded={asking === decision}
            disabled={disabled}
            onClick={() => setAsking(asking === decision ? null : decision)}
          >
            {recorded === decision && <Check size={18} aria-hidden="true" />}
            {WITH_NOTE[decision].button}
          </Button>
        ))}
      </div>
      {asking && (
        <div ref={form} key={asking}>
          <NoteForm
            label={WITH_NOTE[asking].label}
            submitLabel={WITH_NOTE[asking].submit}
            variant="secondary"
            disabled={disabled}
            onSubmit={async (note) => {
              const failure = await onSave(asking, note)
              if (!failure) setAsking(null)
              return failure
            }}
          />
        </div>
      )}
      <ErrorMessage message={error} />
      {held && (
        <p className="text-sm text-muted">
          {recorded
            ? 'Recorded. It takes effect when you accept the handoff, and you can change it until then.'
            : 'Your decision takes effect when you accept the handoff.'}
        </p>
      )}
    </div>
  )
}

interface TaskCardProps {
  handoffId: string
  /** Null if it is not known here. */
  handoff: Handoff | null
  item: HandoffItem
  user: User
  nameOf: (userId: string) => string | null
  disabled: boolean
  run: Run
  children?: React.ReactNode
}

/** One task, as a row of a list. */
export const TaskCard: React.FC<TaskCardProps> = ({
  handoffId,
  handoff,
  item,
  user,
  nameOf,
  disabled,
  run,
  children,
}) => {
  const now = useNow()
  const can = itemPermissions(item, handoff, user)
  const person = (id: string) => (id === user.id ? 'you' : (nameOf(id) ?? 'another user'))
  const proposedTo = item.proposed_to ? person(item.proposed_to) : null
  const transfer = {
    NONE: null,
    PROPOSED: proposedTo && `Offered to ${proposedTo}, not yet taken`,
    ACCEPTED: 'Taken on by the present owner',
    DECLINED: 'Declined, so it stays with the present owner',
    QUERIED: `${proposedTo ? `Queried by ${proposedTo}` : 'Queried'}, waiting for the owner to answer`,
  }[item.transfer_state]
  const act = (request: () => Promise<unknown>, success: string) => run('item', request, success)
  // The forms show their own errors; a select or a lone button has nowhere else to.
  const [error, setError] = useState('')
  const actHere = async (request: () => Promise<unknown>, success: string) => {
    setError('')
    setError(await act(request, success))
  }
  const open = item.status !== 'COMPLETED'

  return (
    <li className="row space-y-3">
      <div className="break-words">
        <h3 className="text-base">{item.title}</h3>
        {children}
        {item.description && <p>{item.description}</p>}
        <p className="text-sm">
          {ITEM_TYPE_LABELS[item.item_type]}.{' '}
          {item.due_date ? `Due ${formatDateTime(item.due_date)}` : 'No due date'}. Progress:{' '}
          {ITEM_STATUS_LABELS[item.status]}.
        </p>
        {/* As the server names them: the receiver check asks for the owner in this form. */}
        <p className="text-sm">
          Owner:{' '}
          <strong title={item.owner_email ?? undefined}>
            {personName(item.owner_name)}
            {item.owner_id === user.id && ' (you)'}
          </strong>
          {transfer && `. ${transfer}.`}
        </p>
        {open && (
          <p className="text-sm empty:hidden print:hidden">
            <Due value={item.due_date} now={now} beside />
          </p>
        )}
        {item.transfer_note && <p className="text-sm">Note: {item.transfer_note}</p>}
        {item.reply_note && <p className="text-sm">Owner's answer: {item.reply_note}</p>}
      </div>

      {can.work && (
        <div className="max-w-xs print:hidden">
          <Field label={`Progress of "${item.title}"`}>
            {(props) => (
              <select
                {...props}
                value={item.status}
                disabled={disabled}
                onChange={(e) =>
                  void actHere(
                    () =>
                      api.updateItemStatus(
                        handoffId,
                        item.id,
                        e.target.value as ItemStatus,
                        item.version,
                      ),
                    'Task updated',
                  )
                }
                className="input-base"
              >
                {Object.entries(ITEM_STATUS_LABELS).map(([value, label]) => (
                  <option key={value} value={value}>
                    {label}
                  </option>
                ))}
              </select>
            )}
          </Field>
        </div>
      )}

      {can.decide && (
        <DecisionButtons
          item={item}
          held={handoff?.status === 'PENDING_REVIEW'}
          disabled={disabled}
          onSave={(decision, note) =>
            act(() => api.decideItem(handoffId, item.id, decision, note), 'Decision saved')
          }
        />
      )}

      {can.reply && (
        <div className="print:hidden">
          <NoteForm
            label={`Answer the query on "${item.title}"`}
            submitLabel="Answer and offer again"
            variant="secondary"
            disabled={disabled}
            onSubmit={(note) => act(() => api.replyItem(handoffId, item.id, note), 'Answer sent')}
          />
        </div>
      )}

      {can.propose && (
        <Button
          variant="secondary"
          size="sm"
          className="print:hidden"
          disabled={disabled}
          onClick={() => void actHere(() => api.proposeItem(handoffId, item.id), 'Task offered')}
        >
          Offer to the other person<span className="sr-only">: {item.title}</span>
        </Button>
      )}

      <ErrorMessage message={error} />

      {can.reassign && (
        <div className="max-w-md print:hidden">
          <ReassignForm
            label={`Reassign "${item.title}" (admin)`}
            disabled={disabled}
            onSubmit={(to, reason) =>
              act(() => api.reassignItem(handoffId, item.id, to, reason), 'Task reassigned')
            }
          />
        </div>
      )}
    </li>
  )
}
