// Questions to the sender: asked on the handoff page, answered by the sender.
import React, { useEffect, useRef, useState } from 'react'
import { Link } from 'react-router-dom'
import type { InboxQuestion, Question } from '../../types'
import { focusLost } from '../../utils/focus'
import { formatDateTime } from '../../utils/format'
import { personName } from '../../utils/people'
import { agoText } from '../../utils/time'
import { buttonClass } from '../../utils/ui'
import { Button } from '../common/Button'
import { ErrorMessage } from '../common/ErrorMessage'
import { NoteForm } from './NoteForm'

interface AskProps {
  /** What the button says, and which fact it is about, for a screen reader. */
  button: string
  about?: string
  disabled: boolean
  /** Resolves to the error to show, or '' on success. */
  onAsk: (text: string) => Promise<string>
}

/** A button that opens the form for one question, in place. */
export const AskSender: React.FC<AskProps> = ({ button, about, disabled, onAsk }) => {
  const [open, setOpen] = useState(false)
  const [asked, setAsked] = useState(0)
  const root = useRef<HTMLDivElement>(null)

  useEffect(() => {
    if (open) root.current?.querySelector('textarea')?.focus()
  }, [open])

  // The form is gone: back to the button that opened it, unless the user is elsewhere by now.
  useEffect(() => {
    if (asked && focusLost()) root.current?.querySelector('button')?.focus()
  }, [asked])

  return (
    <div ref={root} className="space-y-3 print:hidden">
      <Button variant="secondary" size="sm" aria-expanded={open} onClick={() => setOpen(!open)}>
        {button}
        {about && <span className="sr-only">: {about}</span>}
      </Button>
      {open && (
        <NoteForm
          label={about ? `Your question about ${about}` : 'Your question to the sender'}
          submitLabel="Send the question"
          variant="secondary"
          maxLength={500}
          disabled={disabled}
          onSubmit={async (text) => {
            const failure = await onAsk(text)
            if (!failure) {
              setOpen(false)
              setAsked((n) => n + 1)
            }
            return failure
          }}
        />
      )}
    </div>
  )
}

type Answer = (questionId: string, text: string, changesContent: boolean) => Promise<string>

const AnswerForm: React.FC<{
  id: string
  number: number
  describedBy: string
  /** Offer to send the handoff back to draft with the answer. */
  offerChange: boolean
  disabled: boolean
  onAnswer: Answer
}> = ({ id, number, describedBy, offerChange, disabled, onAnswer }) => {
  const [changes, setChanges] = useState(false)

  return (
    <div className="print:hidden">
      <NoteForm
        label={`Your answer to question ${number}`}
        submitLabel={
          <>
            Send answer<span className="sr-only"> to question {number}</span>
          </>
        }
        variant="secondary"
        maxLength={500}
        disabled={disabled}
        onSubmit={(text) => onAnswer(id, text, offerChange && changes)}
      >
        {offerChange && (
          <label className="flex min-h-11 cursor-pointer items-center gap-3">
            <input
              type="checkbox"
              className="size-5 shrink-0 accent-accent"
              aria-describedby={describedBy}
              checked={changes}
              onChange={(e) => setChanges(e.target.checked)}
            />
            <span className="min-w-0">
              This changes the handoff. Send it back to draft so I can correct it.
            </span>
          </label>
        )}
      </NoteForm>
    </div>
  )
}

const About: React.FC<{ about: string | null }> = ({ about }) =>
  about ? <p className="text-sm text-muted">About: {about}</p> : null

interface QuestionsProps {
  /** Unanswered first, as the server sends them; undefined if they could not be loaded. */
  questions: Question[] | undefined
  error: string
  onRetry: () => void
  disabled: boolean
  onAsk?: (text: string) => Promise<string>
  /** For the sender. */
  onAnswer?: Answer
  offerChange?: boolean
}

export const Questions: React.FC<QuestionsProps> = ({
  questions,
  error,
  onRetry,
  disabled,
  onAsk,
  onAnswer,
  offerChange = false,
}) => (
  <section aria-labelledby="questions-title" className="panel space-y-3 print:border-0 print:p-0">
    <h2 id="questions-title" className="text-lg">
      Questions to the sender
    </h2>
    {error && (
      <div className="space-y-2 print:hidden">
        <ErrorMessage message={`The questions could not be loaded. ${error}`} quiet />
        <Button variant="secondary" onClick={onRetry}>
          Try again
        </Button>
      </div>
    )}
    {questions?.length === 0 && <p className="text-muted">No questions yet.</p>}
    {!!questions?.length && (
      <ol className="divide-y divide-line">
        {questions.map((question, index) => {
          const textId = `question-${question.id}`
          return (
            <li key={question.id} className="space-y-2 py-3 break-words first:pt-0 last:pb-0">
              <div id={textId}>
                <About about={question.about} />
                <p className="font-semibold whitespace-pre-line">{question.text}</p>
                <p className="text-sm text-muted">
                  Asked by {personName(question.asked_by_name)},{' '}
                  {formatDateTime(question.asked_at)}
                </p>
              </div>
              {question.answer !== null ? (
                <div>
                  <p className="whitespace-pre-line">Answer: {question.answer}</p>
                  <p className="text-sm text-muted">
                    By {personName(question.answered_by_name)},{' '}
                    {formatDateTime(question.answered_at)}
                  </p>
                </div>
              ) : onAnswer ? (
                <AnswerForm
                  id={question.id}
                  number={index + 1}
                  describedBy={textId}
                  offerChange={offerChange}
                  disabled={disabled}
                  onAnswer={onAnswer}
                />
              ) : (
                <p className="text-muted">Not answered yet.</p>
              )}
            </li>
          )
        })}
      </ol>
    )}
    {onAsk && <AskSender button="Ask the sender" disabled={disabled} onAsk={onAsk} />}
  </section>
)

/** A question waiting for this user, in a list of rows. */
export const InboxRow: React.FC<{ question: InboxQuestion; now: number }> = ({
  question,
  now,
}) => {
  const name = question.patient_name ?? 'Unknown patient'
  return (
    <li className="row flex flex-col gap-2 md:flex-row md:items-center md:justify-between md:gap-5">
      <div className="min-w-0 break-words">
        <h3>{name}</h3>
        <About about={question.about} />
        <p className="whitespace-pre-line">{question.text}</p>
        <p className="text-sm text-muted">
          Asked by {personName(question.asked_by_name)}, {agoText(question.asked_at, now)}
        </p>
      </div>
      <Link to={`/handoffs/${question.handoff_id}`} className={`${buttonClass('secondary')} shrink-0`}>
        Answer<span className="sr-only"> the question about {name}</span>
      </Link>
    </li>
  )
}
