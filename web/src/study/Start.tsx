// The facilitator's page: a number from the list and the consent, and no name anywhere.
import React, { useState } from 'react'
import { Button } from '../components/common/Button'
import { ErrorMessage } from '../components/common/ErrorMessage'
import { Field } from '../components/common/Field'
import { AS_TYPED } from '../utils/answers'
import { CONSENT_FORM, study, type Screen } from './api'
import { Frame, StepTitle } from './Frame'
import { useStep } from './useStep'

export const Start: React.FC<{ now: Screen<'START'> }> = ({ now }) => {
  const { send, busy, error } = useStep()
  const [number, setNumber] = useState('')
  const [year, setYear] = useState('')
  const [consent, setConsent] = useState(false)
  const [problem, setProblem] = useState('')
  const isNumber = /^\s*\d{1,4}\s*$/.test(number)

  return (
    <Frame title="Start a session">
      <StepTitle>Start a session</StepTitle>
      <form
        noValidate
        autoComplete="off"
        className="space-y-5"
        onSubmit={(e) => {
          e.preventDefault()
          setProblem(
            isNumber && !consent ? 'Tick that the consent form is signed. Nobody starts without it.' : '',
          )
          if (isNumber && consent) {
            void send(() => study.start(Number(number), year ? Number(year) : null))
          } else if (!isNumber) setProblem('Enter the participant number from the list.')
        }}
      >
        <p>
          For the person who runs the study. This session compares {now.conditions} ways to accept
          a handoff. Recruit nobody before the college has answered in writing.
        </p>
        <p>
          <a href={CONSENT_FORM} target="_blank" rel="noreferrer" className="link">
            Print the consent form (opens in a new tab)
          </a>
        </p>
        <Field
          label="Participant number"
          hint="The next one on the assignment list. Never enter a name."
        >
          {(props) => (
            <input
              {...props}
              {...AS_TYPED}
              inputMode="numeric"
              maxLength={4}
              className="input-base max-w-40 text-lg"
              value={number}
              onChange={(e) => setNumber(e.target.value)}
            />
          )}
        </Field>
        <Field label="Year of study (if they want to say)">
          {(props) => (
            <select
              {...props}
              className="input-base max-w-40"
              value={year}
              onChange={(e) => setYear(e.target.value)}
            >
              <option value="">Not given</option>
              {[1, 2, 3, 4, 5, 6, 7].map((value) => (
                <option key={value}>{value}</option>
              ))}
            </select>
          )}
        </Field>
        <label className="flex min-h-11 cursor-pointer items-center gap-3">
          <input
            type="checkbox"
            autoComplete="off"
            className="size-5 shrink-0 accent-accent"
            checked={consent}
            onChange={(e) => setConsent(e.target.checked)}
          />
          The participant has signed the consent form and has a copy
        </label>
        <ErrorMessage message={problem || error} />
        <Button type="submit" disabled={busy}>
          Start the session
        </Button>
      </form>
    </Frame>
  )
}
