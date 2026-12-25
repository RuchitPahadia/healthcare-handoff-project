// After the handoffs: the break, the recall test, the ratings and the last page.
import React, { useEffect, useState } from 'react'
import { Button } from '../components/common/Button'
import { ErrorMessage } from '../components/common/ErrorMessage'
import { Field } from '../components/common/Field'
import { AS_TYPED } from '../utils/answers'
import { study, type Ratings as Given, type Screen } from './api'
import { Frame, StepTitle } from './Frame'
import { clock, puzzle } from './puzzles'
import { useStep } from './useStep'

const Puzzles: React.FC = () => {
  const [now, setNow] = useState(() => puzzle())
  const [text, setText] = useState('')
  const [said, setSaid] = useState('')

  return (
    <form
      autoComplete="off"
      className="panel space-y-3"
      onSubmit={(e) => {
        e.preventDefault()
        if (!text.trim()) return
        setSaid(Number(text) === now.answer ? 'Right.' : `It was ${now.answer}.`)
        setText('')
        setNow(puzzle())
      }}
    >
      <Field label={now.text}>
        {(props) => (
          <input
            {...props}
            {...AS_TYPED}
            inputMode="numeric"
            maxLength={6}
            className="input-base max-w-40 text-lg"
            value={text}
            onChange={(e) => setText(e.target.value)}
          />
        )}
      </Field>
      <p role="status" className="min-h-6">
        {said}
      </p>
      <Button type="submit" variant="secondary">
        Next puzzle
      </Button>
    </form>
  )
}

export const Break: React.FC<{ now: Screen<'BREAK'> }> = ({ now }) => {
  const { send, busy, error } = useStep()
  const [left, setLeft] = useState(now.seconds_left)

  // Only what is shown. The server keeps the time, and refuses to go on too early.
  useEffect(() => {
    const end = Date.now() + now.seconds_left * 1000
    const tick = () => setLeft(Math.max(0, Math.ceil((end - Date.now()) / 1000)))
    const timer = setInterval(tick, 1000)
    return () => clearInterval(timer)
  }, [now.seconds_left])

  return (
    <Frame title="Break" place={now}>
      <StepTitle>Break</StepTitle>
      <div className="space-y-5">
        <p className="text-lg">
          Five minutes with something else. Solve as many puzzles as you like. Nothing you enter
          here is stored.
        </p>
        {left > 0 && <p>Time left: {clock(left)}</p>}
        <p role="status" className={left > 0 ? 'sr-only' : ''}>
          {left > 0 ? '' : 'The break is over.'}
        </p>
        {left === 0 && (
          <Button disabled={busy} onClick={() => void send(() => study.endBreak(now.step))}>
            Go on
          </Button>
        )}
        <ErrorMessage message={error} />
        <Puzzles />
      </div>
    </Frame>
  )
}

export const Recall: React.FC<{ now: Screen<'RECALL'> }> = ({ now }) => {
  const { send, busy, error } = useStep()
  const [answers, setAnswers] = useState(() => now.questions.map(() => ''))
  const title = `Questions about ${now.patient_name}`

  return (
    <Frame title={title} place={now}>
      <StepTitle>{title}</StepTitle>
      <form
        noValidate
        autoComplete="off"
        className="space-y-5"
        onSubmit={(e) => {
          e.preventDefault()
          void send(() => study.recall(now.step, answers))
        }}
      >
        <p>
          Patient {now.number} of {now.of}. Answer from memory, in a few words. Spelling does not
          matter. Leave a question empty if you do not know. You cannot come back to this page.
        </p>
        {now.questions.map((question, index) => (
          <Field key={question} label={`${index + 1}. ${question}`}>
            {(props) => (
              <input
                {...props}
                {...AS_TYPED}
                type="text"
                maxLength={500}
                className="input-base text-lg"
                value={answers[index]}
                onChange={(e) =>
                  setAnswers((old) => old.map((a, i) => (i === index ? e.target.value : a)))
                }
                // Enter would save the page with the rest of it still empty.
                onKeyDown={(e) => {
                  if (e.key === 'Enter') e.preventDefault()
                }}
              />
            )}
          </Field>
        ))}
        <ErrorMessage message={error} />
        <Button type="submit" disabled={busy}>
          Save and go on
        </Button>
      </form>
    </Frame>
  )
}

const SCALES: [keyof Given, string, string, string][] = [
  ['demanding', 'How demanding was the check?', 'Not at all', 'Very'],
  ['annoying', 'How annoying was the check?', 'Not at all', 'Very'],
  ['would_use', 'Would you use such a check?', 'Certainly not', 'Certainly'],
]

export const Ratings: React.FC<{ now: Screen<'RATINGS'> }> = ({ now }) => {
  const { send, busy, error } = useStep()
  const [given, setGiven] = useState<Given>({ demanding: null, annoying: null, would_use: null })

  return (
    <Frame title="Three last questions" place={now}>
      <StepTitle>Three last questions</StepTitle>
      <form
        autoComplete="off"
        className="space-y-7"
        onSubmit={(e) => {
          e.preventDefault()
          void send(() => study.ratings(now.step, given))
        }}
      >
        <p>
          The check is the part where the handoff was hidden and you were asked about it. You may
          leave a question out.
        </p>
        {SCALES.map(([key, question, low, high]) => (
          <fieldset key={key}>
            <legend className="mb-2 text-lg font-semibold">{question}</legend>
            <div className="grid max-w-120 grid-cols-7 gap-1.5">
              {[1, 2, 3, 4, 5, 6, 7].map((value) => (
                <label
                  key={value}
                  className="flex min-h-14 cursor-pointer flex-col items-center justify-center gap-1 rounded-control border border-control bg-surface py-2 has-checked:border-accent has-checked:ring-1 has-checked:ring-accent has-checked:ring-inset"
                >
                  <input
                    type="radio"
                    name={key}
                    className="size-5 accent-accent"
                    aria-label={
                      value === 1 ? `1, ${low}` : value === 7 ? `7, ${high}` : String(value)
                    }
                    checked={given[key] === value}
                    onChange={() => setGiven((old) => ({ ...old, [key]: value }))}
                  />
                  <span aria-hidden="true">{value}</span>
                </label>
              ))}
            </div>
            <p aria-hidden="true" className="mt-1 flex max-w-120 justify-between text-sm text-muted">
              <span>1: {low}</span>
              <span>7: {high}</span>
            </p>
          </fieldset>
        ))}
        <ErrorMessage message={error} />
        <Button type="submit" disabled={busy}>
          Save and finish
        </Button>
      </form>
    </Frame>
  )
}

export const End: React.FC<{ now: Screen<'END'> }> = ({ now }) => {
  const { send, busy, error } = useStep()
  return (
    <Frame title="Thank you" wide>
      <StepTitle>Thank you</StepTitle>
      <div className="space-y-5">
        {now.stopped && <p>The session was stopped. What was recorded until then is kept.</p>}
        {now.slips.length > 0 && (
          <>
            <p>
              Each of these handoffs held one mistake by the sender. It was put there on purpose,
              because real handoffs can hold mistakes too. All patients were invented.
            </p>
            <div className="panel overflow-x-auto">
              <table className="w-full text-left">
                <caption className="sr-only">The mistake in each handoff</caption>
                <thead>
                  <tr className="border-b border-line">
                    {['Patient', 'Question', 'The handoff said', 'The record says'].map((h) => (
                      <th key={h} scope="col" className="py-2 pr-4">
                        {h}
                      </th>
                    ))}
                  </tr>
                </thead>
                <tbody className="divide-y divide-line">
                  {now.slips.map((slip) => (
                    <tr key={slip.patient}>
                      <th scope="row" className="py-2 pr-4 font-semibold">
                        {slip.patient}
                      </th>
                      <td className="py-2 pr-4">{slip.question}</td>
                      <td className="py-2 pr-4">{slip.sent}</td>
                      <td className="py-2">{slip.record}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </>
        )}
        <p>
          To have your data deleted later, give your participant number, {now.participant}, to the
          student who runs the study. It stands on your copy of the consent form.
        </p>
        <ErrorMessage message={error} />
        <Button disabled={busy} onClick={() => void send(() => study.close())}>
          Close this session
        </Button>
      </div>
    </Frame>
  )
}
