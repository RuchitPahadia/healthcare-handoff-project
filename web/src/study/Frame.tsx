// The frame of every page of the study: no menu, no way back, and the button to stop.
import React, { useEffect, useRef, useState } from 'react'
import { Button } from '../components/common/Button'
import { ErrorMessage } from '../components/common/ErrorMessage'
import { Footer } from '../components/common/Layout'
import { Modal } from '../components/common/Modal'
import { study, type StopReason } from './api'
import { useStep } from './useStep'

const STOP_REASONS: [StopReason, string][] = [
  ['NOT_GIVEN', 'No reason given'],
  ['PARTICIPANT', 'The participant wants to stop'],
  ['TIME', 'No time left'],
  ['TECHNICAL', 'Technical problem'],
]

const StopForm: React.FC = () => {
  const [reason, setReason] = useState<StopReason>('NOT_GIVEN')
  const { send, busy, error } = useStep()

  return (
    <form
      className="space-y-4"
      onSubmit={(e) => {
        e.preventDefault()
        void send(() => study.stop(reason))
      }}
    >
      <p>
        This ends the session for good. What was recorded so far is kept, unless the participant
        asks for it to be deleted.
      </p>
      <fieldset>
        <legend className="mb-1 font-semibold">Why</legend>
        {STOP_REASONS.map(([value, label]) => (
          <label key={value} className="flex min-h-11 cursor-pointer items-center gap-3">
            <input
              type="radio"
              name="reason"
              className="size-5 shrink-0 accent-accent"
              checked={reason === value}
              onChange={() => setReason(value)}
            />
            {label}
          </label>
        ))}
      </fieldset>
      <ErrorMessage message={error} />
      <Button type="submit" disabled={busy}>
        Stop the session
      </Button>
    </form>
  )
}

export const StopButton: React.FC = () => {
  const [open, setOpen] = useState(false)
  return (
    <>
      <Button
        variant="secondary"
        className="border-on-shell! bg-transparent! text-on-shell! hover:bg-shell-current! focus-visible:outline-on-shell"
        onClick={() => setOpen(true)}
      >
        Stop the session
      </Button>
      <Modal isOpen={open} onClose={() => setOpen(false)} title="Stop the session">
        <StopForm />
      </Modal>
    </>
  )
}

/** The heading of a step. It takes focus, so a screen reader says what comes next. */
export const StepTitle: React.FC<{ children: React.ReactNode }> = ({ children }) => {
  const ref = useRef<HTMLHeadingElement>(null)
  useEffect(() => ref.current?.focus({ preventScroll: true }), [])
  return (
    <h2 ref={ref} tabIndex={-1} className="mb-3 text-2xl break-words">
      {children}
    </h2>
  )
}

interface FrameProps {
  title: string
  place?: { participant: number; step: number; steps: number }
  wide?: boolean
  children: React.ReactNode
}

export const Frame: React.FC<FrameProps> = ({ title, place, wide = false, children }) => {
  useEffect(() => {
    document.title = `${title}, study`
  }, [title])

  return (
    <div className="flex min-h-dvh flex-col">
      <header className="flex min-h-16 flex-wrap items-center justify-between gap-3 bg-shell px-4 py-2 text-on-shell sm:px-8 print:hidden">
        <div className="flex flex-wrap items-baseline gap-x-4">
          <h1 className="text-lg">Study session</h1>
          {place && (
            <p>
              Participant {place.participant}, step {place.step} of {place.steps}
            </p>
          )}
        </div>
        {place && <StopButton />}
      </header>
      <main className="flex-1">
        <p className="hidden p-4 print:block">Printing is off during a session of the study.</p>
        <div
          className={`mx-auto w-full px-4 py-6 sm:px-6 print:hidden ${wide ? 'max-w-240' : 'max-w-170 sm:py-10'}`}
        >
          {children}
        </div>
      </main>
      <Footer />
    </div>
  )
}
