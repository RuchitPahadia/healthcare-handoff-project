import React from 'react'
import { Check } from 'lucide-react'
import type { Handoff } from '../../types'

const Step: React.FC<{ number: number; done: boolean; children: React.ReactNode }> = ({
  number,
  done,
  children,
}) => (
  <li className="flex gap-3">
    <span
      aria-hidden="true"
      className={`flex size-7 shrink-0 items-center justify-center rounded-full border text-sm font-semibold ${
        done ? 'border-stable bg-stable text-surface' : 'border-control'
      }`}
    >
      {done ? <Check size={16} /> : number}
    </span>
    <div className="min-w-0 space-y-1">
      {children}
      {done && <span className="sr-only">Done.</span>}
    </div>
  </li>
)

/** What the receiver does before they can accept. */
export const ReceiverSteps: React.FC<{
  handoff: Handoff
  /** Tasks offered to the receiver, and how many of them still wait for a decision. */
  offered: number
  undecided: number
}> = ({ handoff: { check }, offered, undecided }) => (
  <ol className="space-y-4">
    <Step number={1} done={check.passed}>
      <p>Read the handoff</p>
    </Step>
    <Step number={2} done={undecided === 0}>
      <p>Decide each task</p>
      <p className="text-sm text-muted">
        {undecided > 0
          ? `${undecided} still to decide`
          : offered > 0
            ? 'All decided'
            : 'No tasks were offered to you'}
      </p>
    </Step>
    <Step number={3} done={check.passed}>
      <p>Pass the check</p>
      {check.passed ? (
        <p className="text-sm text-muted">Passed for the current content</p>
      ) : check.attempts_left > 0 ? (
        <>
          <p id="check-explain" className="text-sm text-muted">
            When you start, this handoff is hidden from you while you answer a few questions about
            it, one at a time. To pass, your first answer to every question must be right. You can
            stop to read the handoff again at any point: this uses no attempt the first two times,
            unless you had already missed a question.
          </p>
          <p className="text-sm">
            Attempts left: {check.attempts_left}. Failed so far: {check.failed_count}.
          </p>
        </>
      ) : (
        <p role="status">
          <strong>No check attempts left for this content.</strong> Talk to the sender and return
          the handoff to them, or use the emergency override.
        </p>
      )}
    </Step>
  </ol>
)
