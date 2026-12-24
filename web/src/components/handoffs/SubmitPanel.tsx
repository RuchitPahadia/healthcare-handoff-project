// What the readiness check found, and sending the draft.
import React, { useState } from 'react'
import type { Acknowledgement, Finding, HandoffItem, ReadinessCheck, Fact } from '../../types'
import {
  fieldLabel,
  findingKey,
  findingTarget,
  findingText,
  reasonKey,
} from '../../utils/findings'
import { focusHeading } from '../../utils/focus'
import { Button } from '../common/Button'
import { ErrorMessage } from '../common/ErrorMessage'
import { Field } from '../common/Field'
import { Note } from '../common/Note'

const MIN_REASON = 5

/** A check's findings, with the version, the facts and the editor rows they are about. */
export type Findings = ReadinessCheck & {
  version: number
  facts: Fact[]
  rowKeys: Map<string, number>
}

const CONTROLS = 'input, select, textarea, button'

function goTo({ control, section }: { control: string; section: string }) {
  const place = document.querySelector<HTMLElement>(`[data-field="${control}"]`)
  const target = place?.matches(CONTROLS)
    ? place
    : (place?.querySelector<HTMLElement>('input:checked') ??
      place?.querySelector<HTMLElement>(CONTROLS))
  if (!target) return focusHeading(document.getElementById(section))
  target.focus()
  target.scrollIntoView({ block: 'center' })
}

interface SummaryProps {
  findings: Findings | null
  items: HandoffItem[]
  error: string
  onRetry: () => void
}

const count = (n: number, noun: string) => `${n} ${noun}${n === 1 ? '' : 's'}`

/** The result in one line, for a screen reader. */
function outcome(findings: Findings | null, error: string) {
  if (error) return 'The draft could not be checked.'
  if (!findings) return 'Checking the draft...'
  const { blocks, warnings } = findings
  if (!blocks.length && !warnings.length) return 'Nothing stops sending.'
  return `${count(blocks.length, 'problem')}, ${count(warnings.length, 'warning')}.`
}

/** At the top of the draft: each finding leads to its field. */
export const FindingsSummary: React.FC<SummaryProps> = (props) => (
  <div>
    {/* Always there, so that a new result is announced. */}
    <p role="status" className="sr-only">
      {outcome(props.findings, props.error)}
    </p>
    <SummaryBody {...props} />
  </div>
)

const SummaryBody: React.FC<SummaryProps> = ({ findings, items, error, onRetry }) => {
  const list = (found: Finding[], { facts, rowKeys }: Findings) => (
    <ul>
      {found.map((f) => (
        <li key={findingKey(f)}>
          <button
            type="button"
            className="link min-h-11 text-left"
            onClick={() => goTo(findingTarget(f.field, facts, rowKeys))}
          >
            {fieldLabel(f.field, facts, items)}: {findingText(f)}
          </button>
        </li>
      ))}
    </ul>
  )
  if (error) {
    return (
      <div className="space-y-2">
        <ErrorMessage message={`The draft could not be checked. ${error}`} quiet />
        <Button variant="secondary" size="sm" onClick={onRetry}>
          Check again
        </Button>
      </div>
    )
  }
  if (!findings) return <p className="text-muted">Checking the draft...</p>
  const { blocks, warnings } = findings
  if (!blocks.length && !warnings.length) return <p>Nothing stops sending.</p>
  return (
    <div className="space-y-3">
      {blocks.length > 0 && (
        <Note kind="stop" title={`Fix ${count(blocks.length, 'problem')} before sending`}>
          {list(blocks, findings)}
        </Note>
      )}
      {warnings.length > 0 && (
        <Note kind="warn" title={`Check ${count(warnings.length, 'warning')}`}>
          {list(warnings, findings)}
        </Note>
      )}
    </div>
  )
}

interface SubmitPanelProps {
  findings: Findings | null
  items: HandoffItem[]
  /** Why the draft cannot be sent now, in words, or ''. */
  blocked: string
  sending: boolean
  /** Resolves to the error to show, or '' on success. */
  onSubmit: (acknowledgements: Acknowledgement[], version: number) => Promise<string>
}

export const SubmitPanel: React.FC<SubmitPanelProps> = ({
  findings,
  items,
  blocked,
  sending,
  onSubmit,
}) => {
  // Kept by code and field, so a reason survives a re-check and a fact's new id.
  const [reasons, setReasons] = useState<Record<string, string>>({})
  const [problem, setProblem] = useState('')

  const warnings = (findings?.warnings ?? []).map((w) => ({
    ...w,
    key: reasonKey(w, findings!.rowKeys),
  }))

  const submit = async (e: React.FormEvent) => {
    e.preventDefault()
    if (!findings || blocked) return
    const acknowledgements = warnings.map((w) => ({
      code: w.code,
      field: w.field,
      reason: (reasons[w.key] ?? '').trim(),
    }))
    if (acknowledgements.some((a) => a.reason.length < MIN_REASON)) {
      setProblem(`Give every warning a reason of at least ${MIN_REASON} characters.`)
      return
    }
    setProblem('')
    // The version to send is the one the findings are about.
    setProblem(await onSubmit(acknowledgements, findings.version))
  }

  return (
    <form onSubmit={submit} className="space-y-4" noValidate>
      {warnings.length > 0 && (
        <p>Fix each warning, or say why the handoff should be sent as it is.</p>
      )}
      {warnings.map((w) => (
        <Field
          key={w.key}
          label={`Reason for warning. ${fieldLabel(w.field, findings!.facts, items)}: ${findingText(w)}`}
        >
          {(props) => (
            <textarea
              {...props}
              className="input-base"
              rows={2}
              maxLength={500}
              required
              value={reasons[w.key] ?? ''}
              onChange={(e) => setReasons((prev) => ({ ...prev, [w.key]: e.target.value }))}
            />
          )}
        </Field>
      ))}
      <ErrorMessage message={problem} />
      {blocked && (
        <p id="send-blocked" className="text-muted">
          {blocked}
        </p>
      )}
      <Button
        type="submit"
        isLoading={sending}
        disabled={!!blocked}
        aria-describedby={blocked ? 'send-blocked' : undefined}
      >
        Send for review
      </Button>
    </form>
  )
}
