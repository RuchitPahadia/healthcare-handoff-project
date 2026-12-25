// The receiver check. This page loads the check only: while one is open, nothing of
// the handoff itself may be on screen or in memory. It is reached by a full page load.
import React, { useCallback, useEffect, useId, useMemo, useRef, useState } from 'react'
import { Link, useNavigate, useParams } from 'react-router-dom'
import { api } from '../api/client'
import { errorMessage, errorStatus } from '../api/errors'
import { Button } from '../components/common/Button'
import { ErrorMessage } from '../components/common/ErrorMessage'
import { Field } from '../components/common/Field'
import { Footer } from '../components/common/Layout'
import { UserPicker, type PickedUser } from '../components/common/UserPicker'
import { OverrideButton } from '../components/handoffs/OverrideButton'
import { announceCheck } from '../hooks/useReloadOnCheck'
import { useResource } from '../hooks/useResource'
import { useToast } from '../hooks/useToast'
import type { AnswerBody, Check, CheckAnswer, CheckQuestion } from '../types'
import {
  answerBody,
  answerProblem,
  AS_TYPED,
  EMPTY_ANSWER,
  HINTS,
  type AnswerDraft,
} from '../utils/answers'
import { MAX_LOCAL_INPUT } from '../utils/format'
import { buttonClass } from '../utils/ui'

/** Where a check's calls go, and where its handoff is read. The study has its own. */
export interface CheckPlace {
  get: () => Promise<Check>
  answer: (questionId: string, answer: AnswerBody) => Promise<CheckAnswer>
  reopen: () => Promise<unknown>
  override: (check: Check, reason: string) => Promise<unknown>
  /** Asked only when the check is over, and the handoff may be read again. */
  attemptsLeft: (check: Check) => Promise<number | null>
  handoffPage: (check: Check) => string
  /** What to do after passing, and when no attempt is left. */
  passed: { text: string; link: string }
  noneLeft: string
  back: { to: string; label: string }
}

const placeOf = (id: string): CheckPlace => ({
  get: () => api.getCheck(id),
  answer: (questionId, answer) => api.answerCheck(id, questionId, answer),
  reopen: () => api.reopenCheck(id),
  override: (check, reason) => api.override(check.handoff_id, reason),
  // Never from the handoff: loading it here would count as having opened it.
  attemptsLeft: (check) => Promise.resolve(check.attempts_left ?? null),
  handoffPage: (check) => `/handoffs/${check.handoff_id}`,
  passed: {
    text: 'You have not accepted yet. Go to the handoff, finish any task decisions, then choose "Accept handoff".',
    link: 'Go to the handoff to accept',
  },
  noneLeft:
    'No attempts are left for this content. Talk to the sender and return the handoff to them from the handoff page, or use the emergency override.',
  back: { to: '/handoffs', label: 'Back to handoffs' },
})

export const CheckPage: React.FC = () => {
  const { id } = useParams<{ id: string }>()
  const place = useMemo(() => placeOf(id!), [id])
  return <CheckView key={id} place={place} />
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

/**
 * A heading that takes focus when it appears, so a screen reader reads the new step.
 * Not where an input takes it instead.
 */
const StepHeading: React.FC<{
  id?: string
  describedBy?: string
  focus?: boolean
  children: React.ReactNode
}> = ({ id, describedBy, focus = true, children }) => {
  const ref = useRef<HTMLHeadingElement>(null)
  useEffect(() => {
    if (focus) ref.current?.focus()
  }, [focus])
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

/** The options. Keys 1 to 5 choose one; only Enter or the button sends it. */
const ChoiceList: React.FC<{
  question: CheckQuestion
  value: string
  onChange: (value: string) => void
}> = ({ question, value, onChange }) => {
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
            autoComplete="off"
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

interface AnswerProps {
  question: CheckQuestion
  draft: AnswerDraft
  onChange: (changes: Partial<AnswerDraft>) => void
  /** What is wrong with the answer, shown at its field. */
  error: string
  /** Ids of the question and its place, read with the field. */
  describedBy: string
}

const NameInput: React.FC<AnswerProps> = ({ draft, onChange, error, describedBy }) => (
  <Field label="Name" hint={HINTS.NAME} error={error} describedBy={describedBy}>
    {(props) => (
      <input
        {...props}
        {...AS_TYPED}
        type="text"
        maxLength={200}
        className="input-base text-lg"
        value={draft.text}
        onChange={(e) => onChange({ text: e.target.value })}
      />
    )}
  </Field>
)

const DoseInput: React.FC<AnswerProps> = ({ question, draft, onChange, error, describedBy }) => {
  const name = useId()
  const errorId = useId()
  const unitMissing = !!error && !!draft.amount.trim() && !draft.unit

  return (
    <div className="space-y-4">
      {/* Text, not type="number": that would empty what it cannot read, and hide it. */}
      <Field
        label="Amount"
        hint={HINTS.DOSE}
        describedBy={[describedBy, error && errorId].filter(Boolean).join(' ')}
      >
        {(props) => (
          <input
            {...props}
            {...AS_TYPED}
            type="text"
            inputMode="decimal"
            maxLength={20}
            aria-invalid={error && !unitMissing ? true : undefined}
            className="input-base text-lg"
            value={draft.amount}
            onChange={(e) => onChange({ amount: e.target.value })}
          />
        )}
      </Field>
      <fieldset aria-describedby={error ? errorId : undefined}>
        <legend className="mb-1 font-semibold">Unit</legend>
        <div className="grid grid-cols-2 gap-2 sm:grid-cols-4">
          {question.units.map((unit, index) => (
            <label
              key={unit}
              className="flex min-h-11 cursor-pointer items-center gap-3 rounded-control border border-control bg-surface px-3 py-2 has-checked:border-accent has-checked:ring-1 has-checked:ring-accent has-checked:ring-inset"
            >
              <input
                type="radio"
                name={name}
                autoComplete="off"
                className="size-5 shrink-0 accent-accent"
                data-wanted={(unitMissing && !index) || undefined}
                checked={draft.unit === unit}
                onChange={() => onChange({ unit })}
              />
              <span className="min-w-0 break-words">{unit}</span>
            </label>
          ))}
        </div>
      </fieldset>
      {error && (
        <p id={errorId} role="alert" className="font-semibold text-unstable">
          {error}
        </p>
      )}
    </div>
  )
}

const TimeInput: React.FC<AnswerProps> = ({ question, draft, onChange, error, describedBy }) => {
  const zoneId = useId()
  return (
    <div>
      <Field
        label="Date and time"
        hint={HINTS.TIME}
        error={error}
        describedBy={`${describedBy} ${zoneId}`}
      >
        {(props) => (
          <input
            {...props}
            {...AS_TYPED}
            type="datetime-local"
            max={MAX_LOCAL_INPUT}
            className="input-base text-lg"
            value={draft.time}
            onChange={(e) => onChange({ time: e.target.value })}
          />
        )}
      </Field>
      <p id={zoneId} className="mt-1 break-words">
        Time zone: {question.timezone}
      </p>
    </div>
  )
}

const PersonInput: React.FC<AnswerProps> = ({ draft, onChange, error, describedBy }) => {
  const [person, setPerson] = useState<PickedUser | null>(null)
  const hintId = useId()
  return (
    <div className="space-y-2">
      <p id={hintId} className="text-sm text-muted">
        {HINTS.PERSON}
      </p>
      <UserPicker
        label="Person"
        value={draft.userId ? person : null}
        error={error}
        describedBy={`${describedBy} ${hintId}`}
        onChange={(next) => {
          setPerson(next)
          onChange({ userId: next?.id ?? '' })
        }}
      />
    </div>
  )
}

const TYPED = { NAME: NameInput, DOSE: DoseInput, TIME: TimeInput, PERSON: PersonInput }

const QuestionForm: React.FC<{
  question: CheckQuestion
  /** Its place among the questions; follow-ups are not counted. */
  number: number
  budget: number
  disabled: boolean
  /** Resolves to why the answer was refused as it stands, or ''. */
  onAnswer: (answer: AnswerBody) => Promise<string>
  /** Puts the buttons in the page's row of actions. */
  actions: (buttons: React.ReactNode) => React.ReactNode
}> = ({ question, number, budget, disabled, onAnswer, actions }) => {
  const headingId = useId()
  const progressId = useId()
  const [draft, setDraft] = useState(EMPTY_ANSWER)
  const [problem, setProblem] = useState('')
  const [refusals, setRefusals] = useState(0)
  const inputs = useRef<HTMLFieldSetElement>(null)
  const type = question.answer_type
  const Typed = type === 'CHOICE' ? null : TYPED[type]

  // The input that is wrong or missing, else the first one.
  const focusInput = () => {
    const box = inputs.current
    const wrong = box?.querySelector<HTMLElement>('[data-wanted], [aria-invalid="true"]')
    ;(wrong ?? box?.querySelector<HTMLElement>('input, select'))?.focus()
  }

  // A typed question starts in its field. A list of options starts at the question.
  useEffect(() => {
    if (type !== 'CHOICE') focusInput()
  }, [type])

  // After a refusal, back to what has to be changed.
  useEffect(() => {
    if (refusals && type !== 'CHOICE') focusInput()
  }, [refusals, type])

  const change = (changes: Partial<AnswerDraft>) => {
    setDraft((old) => ({ ...old, ...changes }))
    setProblem('')
  }

  const refuse = (message: string) => {
    setProblem(message)
    if (message) setRefusals((n) => n + 1)
  }

  const send = async (answer: AnswerBody) => {
    setProblem('')
    refuse(await onAnswer(answer))
  }

  return (
    <form
      noValidate
      autoComplete="off"
      onSubmit={(e) => {
        e.preventDefault()
        const answer = answerBody(type, draft)
        if (answer) void send(answer)
        else refuse(answerProblem(type, draft))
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
      <StepHeading id={headingId} describedBy={progressId} focus={!Typed}>
        {question.prompt}
      </StepHeading>
      <fieldset ref={inputs} aria-labelledby={headingId} className="mt-5 mb-3 min-w-0">
        {Typed ? (
          <Typed
            question={question}
            draft={draft}
            onChange={change}
            error={problem}
            describedBy={`${headingId} ${progressId}`}
          />
        ) : (
          <ChoiceList
            question={question}
            value={draft.option}
            onChange={(option) => change({ option })}
          />
        )}
      </fieldset>
      {!Typed && <ErrorMessage message={problem} />}
      {actions(
        <>
          <Button type="submit" disabled={disabled}>
            Submit answer
          </Button>
          {Typed && (
            <Button
              variant="secondary"
              disabled={disabled}
              onClick={() => void send({ not_sure: true })}
            >
              I am not sure
            </Button>
          )}
        </>,
      )}
    </form>
  )
}

interface OutcomeProps {
  check: Check
  place: CheckPlace
}

const Failed: React.FC<OutcomeProps> = ({ check, place }) => {
  const load = useCallback(() => place.attemptsLeft(check), [place, check])
  const { data: left, error } = useResource(load)

  return (
    <>
      <StepHeading>Check not passed</StepHeading>
      <ErrorMessage message={error} />
      {left === 0 ? (
        <p>{place.noneLeft}</p>
      ) : (
        <p>
          Read the handoff again, then start a new check.
          {left !== null && ` Attempts left: ${left}.`}
        </p>
      )}
    </>
  )
}

const Outcome: React.FC<OutcomeProps> = ({ check, place }) => {
  switch (check.status) {
    case 'PASSED':
      return (
        <>
          <StepHeading>Check passed</StepHeading>
          <p>{place.passed.text}</p>
        </>
      )
    case 'FAILED':
      return <Failed check={check} place={place} />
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

/** `place` must be stable. `extra` stands beside the override. */
export const CheckView: React.FC<{ place: CheckPlace; extra?: React.ReactNode }> = ({
  place,
  extra,
}) => {
  const resource = useResource(place.get)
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
  const open = check?.status === 'OPEN'

  useEffect(() => {
    if (open) announceCheck()
  }, [open])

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

  // The check may have moved on in another tab. What is on screen stays if this fails,
  // and what was typed with it.
  const catchUp = () => place.get().then(setAnswered, () => {})

  const answer = async (questionId: string, given: AnswerBody) => {
    // A second press while the first is on its way sends nothing and says nothing.
    if (running.current) return ''
    // Emptied first: the same word twice would not be announced again.
    setAnnounce('')
    let refused = ''
    const failure = await write(async () => {
      try {
        const result = await place.answer(questionId, given)
        setAnswered(result.check)
        setAnnounce(result.correct ? 'Correct.' : 'Not correct.')
        if (!result.correct) setMissed({ sourceLine: result.source_line })
      } catch (err) {
        // Nothing was recorded: the question stays, to be answered again.
        if (errorStatus(err) !== 422) throw err
        refused = errorMessage(err)
      }
    })
    if (failure) {
      setError(failure)
      void catchUp()
    }
    return refused
  }

  const handoffPage = check ? place.handoffPage(check) : place.back.to

  const readAgain = async () => {
    const failure = await write(async () => {
      await place.reopen()
      navigate(handoffPage, { replace: true })
    })
    if (failure) {
      setError(failure)
      void catchUp()
    }
  }

  if (!check) {
    return (
      <CheckFrame>
        {resource.isLoading ? <p>Loading the check...</p> : null}
        <ErrorMessage message={resource.error} />
        <p className="mt-4">
          <Link to={place.back.to} className="link inline-flex min-h-11 items-center">
            {place.back.label}
          </Link>
        </p>
      </CheckFrame>
    )
  }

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
            {check.status === 'PASSED' ? place.passed.link : 'Read the handoff again'}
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
        <div className="flex flex-wrap gap-3">
          {check.status !== 'CONSUMED' && (
            <OverrideButton
              className="border-on-shell! bg-transparent! text-on-shell! hover:bg-shell-current! focus-visible:outline-on-shell"
              disabled={busy}
              onSubmit={(reason) =>
                write(async () => {
                  await place.override(check, reason)
                  addToast('Handoff accepted by override', 'success')
                  navigate(handoffPage, { replace: true })
                })
              }
            />
          )}
          {extra}
        </div>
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
            onAnswer={(given) => answer(check.question!.id, given)}
            actions={actions}
          />
        ) : (
          <div className="space-y-3">
            <Outcome check={check} place={place} />
            {actions()}
          </div>
        )}
      </div>
    </CheckFrame>
  )
}
