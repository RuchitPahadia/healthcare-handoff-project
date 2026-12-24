// The receiver check. This page loads the check only: while one is open, nothing of
// the handoff itself may be on screen or in memory. It is reached by a full page load.
import React, { useCallback, useEffect, useId, useRef, useState } from 'react'
import { Link, useNavigate, useParams } from 'react-router-dom'
import { api } from '../api/client'
import { errorMessage } from '../api/errors'
import { Button } from '../components/common/Button'
import { ErrorMessage } from '../components/common/ErrorMessage'
import { Footer } from '../components/common/Layout'
import { OverrideButton } from '../components/handoffs/OverrideButton'
import { useResource } from '../hooks/useResource'
import { useToast } from '../hooks/useToast'
import type { Check, CheckQuestion } from '../types'
import { buttonClass } from '../utils/ui'

export const CheckPage: React.FC = () => {
  const { id } = useParams<{ id: string }>()
  return <CheckView key={id} id={id!} />
}

/** No navigation and nothing of the handoff: only the name of the step and the override. */
const CheckFrame: React.FC<{ action?: React.ReactNode; children: React.ReactNode }> = ({
  action,
  children,
}) => {
  useEffect(() => {
    document.title = 'Receiver check'
  }, [])

  return (
    <div className="flex min-h-dvh flex-col">
      {/* Not "on-shell": the override's dialog is inside, and its focus ring must not be white. */}
      <header className="flex min-h-16 flex-wrap items-center justify-between gap-3 bg-shell px-4 py-2 text-on-shell sm:px-8 print:hidden">
        <h1 className="text-lg">Receiver check</h1>
        {action}
      </header>
      <main className="flex-1">
        <p className="hidden p-4 print:block">Printing is off during the receiver check.</p>
        <div className="mx-auto w-full max-w-170 px-4 py-6 sm:px-6 sm:py-10 print:hidden">
          {children}
        </div>
      </main>
      <Footer />
    </div>
  )
}

/** A heading that takes focus when it appears, so a screen reader reads the new step. */
const StepHeading: React.FC<{
  id?: string
  describedBy?: string
  children: React.ReactNode
}> = ({ id, describedBy, children }) => {
  const ref = useRef<HTMLHeadingElement>(null)
  useEffect(() => ref.current?.focus(), [])
  return (
    <h2
      ref={ref}
      id={id}
      tabIndex={-1}
      aria-describedby={describedBy}
      className="text-2xl break-words sm:text-question"
    >
      {children}
    </h2>
  )
}

interface AnswerProps {
  question: CheckQuestion
  value: string
  onChange: (value: string) => void
}

/** The options. Keys 1 to 5 choose one; only Enter or the button sends it. */
const ChoiceList: React.FC<AnswerProps> = ({ question, value, onChange }) => {
  const name = useId()
  const list = useRef<HTMLDivElement>(null)

  useEffect(() => {
    const press = (event: KeyboardEvent) => {
      if (event.ctrlKey || event.metaKey || event.altKey || !/^[1-5]$/.test(event.key)) return
      const target = event.target as HTMLElement
      if (target.closest('input:not([type=radio]), textarea, select, [contenteditable]')) return
      if (document.querySelector('dialog[open]')) return
      const radio = list.current?.querySelectorAll('input')[Number(event.key) - 1]
      if (!radio) return
      event.preventDefault()
      // With the focus on the radio, Enter submits the form.
      radio.focus()
      radio.click()
    }
    document.addEventListener('keydown', press)
    return () => document.removeEventListener('keydown', press)
  }, [])

  return (
    <div ref={list} className="space-y-2.5">
      {question.options.map((option, index) => (
        <label
          key={option.id}
          className="flex min-h-14 cursor-pointer items-center gap-3.5 rounded-control border border-control bg-surface px-4 py-3 text-lg has-checked:border-accent has-checked:ring-1 has-checked:ring-accent has-checked:ring-inset"
        >
          <span aria-hidden="true" className="text-muted">
            {index + 1}
          </span>
          <input
            type="radio"
            name={name}
            className="size-5 shrink-0 accent-accent"
            checked={value === option.id}
            onChange={() => onChange(option.id)}
          />
          <span className="min-w-0 break-words">{option.text}</span>
        </label>
      ))}
    </div>
  )
}

// Chosen by the type of question. Today every question is a choice list.
const AnswerInput: React.FC<AnswerProps> = (props) => <ChoiceList {...props} />

const QuestionForm: React.FC<{
  question: CheckQuestion
  /** Its place among the questions; follow-ups are not counted. */
  number: number
  budget: number
  disabled: boolean
  onAnswer: (optionId: string) => void
  /** Puts the submit button in the page's row of actions. */
  actions: (submit: React.ReactNode) => React.ReactNode
}> = ({ question, number, budget, disabled, onAnswer, actions }) => {
  const headingId = useId()
  const progressId = useId()
  const [selected, setSelected] = useState('')
  const [missing, setMissing] = useState(false)

  return (
    <form
      noValidate
      onSubmit={(e) => {
        e.preventDefault()
        if (selected) onAnswer(selected)
        else setMissing(true)
      }}
    >
      <p id={progressId}>
        {question.is_follow_up
          ? 'Follow-up question (it does not count)'
          : `Question ${number} of ${budget}`}
      </p>
      <div aria-hidden="true" className="mt-2.5 mb-7 grid auto-cols-fr grid-flow-col gap-1.5">
        {Array.from({ length: budget }, (_, i) => (
          <i key={i} className={`h-1.5 rounded-[3px] ${i < number ? 'bg-accent' : 'bg-line'}`} />
        ))}
      </div>
      <StepHeading id={headingId} describedBy={progressId}>
        {question.prompt}
      </StepHeading>
      <fieldset aria-labelledby={headingId} className="mt-5 mb-3">
        <AnswerInput
          question={question}
          value={selected}
          onChange={(value) => {
            setSelected(value)
            setMissing(false)
          }}
        />
      </fieldset>
      <ErrorMessage message={missing ? 'Choose one answer.' : ''} />
      {actions(
        <Button type="submit" disabled={disabled}>
          Submit answer
        </Button>,
      )}
    </form>
  )
}

const Failed: React.FC<{ handoffId: string }> = ({ handoffId }) => {
  // The check is over, so the handoff may be read; only the count is kept.
  const load = useCallback(
    () => api.getHandoff(handoffId).then((h) => h.check.attempts_left),
    [handoffId],
  )
  const { data: left, error } = useResource(load)

  return (
    <>
      <StepHeading>Check not passed</StepHeading>
      <ErrorMessage message={error} />
      {left === 0 ? (
        <p>
          No attempts are left for this content. Talk to the sender and return the handoff to them
          from the handoff page, or use the emergency override.
        </p>
      ) : (
        <p>
          Read the handoff again, then start a new check.
          {left !== null && ` Attempts left: ${left}.`}
        </p>
      )}
    </>
  )
}

const Outcome: React.FC<{ check: Check }> = ({ check }) => {
  switch (check.status) {
    case 'PASSED':
      return (
        <>
          <StepHeading>Check passed</StepHeading>
          <p>
            You have not accepted yet. Go to the handoff, finish any task decisions, then choose
            "Accept handoff".
          </p>
        </>
      )
    case 'FAILED':
      return <Failed handoffId={check.handoff_id} />
    case 'VOID':
      return (
        <>
          <StepHeading>This check was closed</StepHeading>
          <p>No attempt was used. Read the handoff, then start a new check.</p>
        </>
      )
    case 'CONSUMED':
      return (
        <>
          <StepHeading>This check has been used</StepHeading>
          <p>The handoff was accepted with it. Nothing more to do here.</p>
        </>
      )
    default:
      return (
        <>
          <StepHeading>No question to show</StepHeading>
          <p>Read the handoff again, then start a new check.</p>
        </>
      )
  }
}

const CheckView: React.FC<{ id: string }> = ({ id }) => {
  const load = useCallback(() => api.getCheck(id), [id])
  const resource = useResource(load)
  // The newest state from an answer; before the first one, the loaded state.
  const [answered, setAnswered] = useState<Check | null>(null)
  /** Set after a wrong answer: shown before anything that follows. */
  const [missed, setMissed] = useState<{ sourceLine: string | null } | null>(null)
  const [announce, setAnnounce] = useState('')
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const running = useRef(false)
  const navigate = useNavigate()
  const { addToast } = useToast()
  const check = answered ?? resource.data

  /** One write at a time; a second click is ignored. */
  const write = async (request: () => Promise<void>) => {
    if (running.current) return 'Another action is still running.'
    running.current = true
    setBusy(true)
    setError('')
    let failure = ''
    try {
      await request()
    } catch (err) {
      failure = errorMessage(err)
    }
    running.current = false
    setBusy(false)
    return failure
  }

  const answer = async (questionId: string, optionId: string) => {
    // Emptied first: the same word twice would not be announced again.
    setAnnounce('')
    const failure = await write(async () => {
      const result = await api.answerCheck(id, questionId, optionId)
      setAnswered(result.check)
      setAnnounce(result.correct ? 'Correct.' : 'Not correct.')
      if (!result.correct) setMissed({ sourceLine: result.source_line })
    })
    if (failure) {
      setError(failure)
      // The check may have moved on in another tab.
      setAnswered(null)
      void resource.reload()
    }
  }

  const handoffPage = check ? `/handoffs/${check.handoff_id}` : '/handoffs'

  const readAgain = async () => {
    const failure = await write(async () => {
      await api.reopenCheck(id)
      navigate(handoffPage, { replace: true })
    })
    if (failure) {
      setError(failure)
      setAnswered(null)
      void resource.reload()
    }
  }

  if (!check) {
    return (
      <CheckFrame>
        {resource.isLoading ? <p>Loading the check...</p> : null}
        <ErrorMessage message={resource.error} />
        <p className="mt-4">
          <Link to="/handoffs" className="link inline-flex min-h-11 items-center">
            Back to handoffs
          </Link>
        </p>
      </CheckFrame>
    )
  }

  const open = check.status === 'OPEN'

  /** The step's own button first, then the way back to the handoff. */
  const actions = (primary?: React.ReactNode) => (
    <div className="mt-6">
      <div className="flex flex-col gap-3 sm:flex-row sm:flex-wrap">
        {primary}
        {open ? (
          <Button variant="secondary" disabled={busy} onClick={() => void readAgain()}>
            Read the handoff again
          </Button>
        ) : (
          <Link
            to={handoffPage}
            replace
            className={buttonClass(missed ? 'secondary' : 'primary')}
          >
            {check.status === 'PASSED' ? 'Go to the handoff to accept' : 'Read the handoff again'}
          </Link>
        )}
      </div>
      {open && (
        <p className="mt-2 text-sm text-muted">
          This closes the check. It counts as a failed attempt if you have already missed a
          question, or have already closed two checks this way.
        </p>
      )}
    </div>
  )

  return (
    <CheckFrame
      action={
        check.status !== 'CONSUMED' && (
          <OverrideButton
            className="border-on-shell! bg-transparent! text-on-shell! hover:bg-shell-current! focus-visible:outline-on-shell"
            disabled={busy}
            onSubmit={(reason) =>
              write(async () => {
                await api.override(check.handoff_id, reason)
                addToast('Handoff accepted by override', 'success')
                navigate(handoffPage, { replace: true })
              })
            }
          />
        )
      }
    >
      <p role="status" className="sr-only">
        {announce}
      </p>
      <div className="space-y-6">
        <ErrorMessage message={error} />
        {open && (
          <p className="text-sm text-muted">
            The handoff is hidden while this check is open. It covers {check.budget} points.
          </p>
        )}
        {missed ? (
          <div className="space-y-3">
            <StepHeading>Not correct</StepHeading>
            <p>The handoff says:</p>
            <blockquote className="rounded-control border border-control bg-surface px-4 py-3 text-lg font-semibold break-words">
              {missed.sourceLine ?? 'No source line was given.'}
            </blockquote>
            {actions(<Button onClick={() => setMissed(null)}>Continue</Button>)}
          </div>
        ) : open && check.question ? (
          <QuestionForm
            key={check.question.id}
            question={check.question}
            number={check.asked}
            budget={check.budget}
            disabled={busy}
            onAnswer={(optionId) => void answer(check.question!.id, optionId)}
            actions={actions}
          />
        ) : (
          <div className="space-y-3">
            <Outcome check={check} />
            {actions()}
          </div>
        )}
      </div>
    </CheckFrame>
  )
}
