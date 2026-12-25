// One page for a draft: every field saves itself, the check shows what is left to do,
// and the draft is sent from here. Nothing of it is kept in browser storage.
import React, { useEffect, useRef, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { api, draftWrites } from '../api/client'
import { answeredElsewhere, errorMessage, isVersionConflict, lockedCheckId } from '../api/errors'
import { Button } from '../components/common/Button'
import { ErrorMessage } from '../components/common/ErrorMessage'
import { Field } from '../components/common/Field'
import { Layout } from '../components/common/Layout'
import { Modal } from '../components/common/Modal'
import { Note } from '../components/common/Note'
import { PageHeading } from '../components/common/PageHeading'
import { Due } from '../components/common/Tags'
import { UserPicker, type PickedUser } from '../components/common/UserPicker'
import { FactRows } from '../components/handoffs/FactRows'
import { SeverityChoice } from '../components/handoffs/HandoffEditor'
import { ItemForm } from '../components/handoffs/ItemForm'
import { LOCKED_SAVE, LockedNote } from '../components/handoffs/LockedNote'
import { Questions } from '../components/handoffs/Questions'
import { FindingsSummary, SubmitPanel, type Findings } from '../components/handoffs/SubmitPanel'
import { ShiftLine } from '../components/shifts/ShiftLine'
import { useNow } from '../hooks/useNow'
import { useRun } from '../hooks/useRun'
import type { Shift } from '../hooks/useShift'
import { useToast } from '../hooks/useToast'
import type { Acknowledgement, Handoff, HandoffItem, Question, User } from '../types'
import {
  isUnsaved,
  planSave,
  rowKeys,
  sameContent,
  valuesOf,
  type DraftField,
  type DraftValues,
  type SavedDraft,
} from '../utils/autosave'
import { FACT_GROUPS } from '../utils/facts'
import {
  ALLERGY_STATUS_LABELS,
  formatDateTime,
  ITEM_TYPE_LABELS,
  MAX_LOCAL_INPUT,
  PRIORITY_LABELS,
} from '../utils/format'
import { setPendingWork } from '../utils/pending'
import { personName } from '../utils/people'
import { nextPatient } from '../utils/shift'

interface DraftProps {
  handoff: Handoff
  items: HandoffItem[] | undefined
  itemsError: string
  /** Asked while it was sent out; the sender may still answer them here. */
  questions: Question[] | undefined
  questionsError: string
  user: User
  reload: () => Promise<unknown>
  /** The shift handover of this draft, once read. */
  shift: Shift | null
}

export const DraftPage: React.FC<DraftProps> = (props) => {
  // Loading the newest version starts the page again from it, dropping what was typed.
  const [start, setStart] = useState({ round: 0, handoff: props.handoff })
  return (
    <Draft
      key={start.round}
      {...props}
      handoff={start.handoff}
      onNewest={(handoff) => setStart((s) => ({ round: s.round + 1, handoff }))}
    />
  )
}

/** How long to say that something typed was lost. */
const LOST_MS = 15_000

/** State that requests can read as it is when they run, not as it was when queued. */
function useLatest<T>(initial: T) {
  const [value, setValue] = useState(initial)
  const ref = useRef(initial)
  const set = (next: T) => {
    ref.current = next
    setValue(next)
  }
  return [value, ref, set] as const
}

/** Requests go one at a time, in the order they were asked for. */
function createQueue() {
  let last: Promise<unknown> = Promise.resolve()
  return <T,>(job: () => Promise<T>): Promise<T> => {
    const result = last.then(job)
    last = result.catch(() => {})
    setPendingWork(last)
    return result
  }
}

function useAutosave(initial: Handoff, reload: () => Promise<unknown>, itemsArrived: boolean) {
  const id = initial.id
  const { addToast } = useToast()
  const [first] = useState(() => valuesOf(initial))
  const [values, valuesRef, setValues] = useLatest(first)
  // What the user has left or chosen: only this is sent, never a half-typed word.
  const [committed, committedRef, setCommitted] = useLatest(first)
  const [saved, savedRef, setSaved] = useLatest<SavedDraft>({ handoff: initial, rows: first.rows })
  const [conflict, conflictRef, setConflict] = useLatest(false)
  // The open check that refused a write. While it is set, nothing is read: a read of a
  // locked handoff leaves for the check, and what was typed would be gone.
  const [lockedBy, lockedRef, setLockedBy] = useLatest<string | null>(null)
  const [failure, setFailure] = useState('')
  const [savedAt, setSavedAt] = useState(0)
  const [findings, setFindings] = useState<Findings | null>(null)
  const [checking, setChecking] = useState(true)
  const [checkError, setCheckError] = useState('')
  const [enqueue] = useState(createQueue)
  const stale = useRef(false)
  const alive = useRef(true)
  const checks = useRef(0)
  const reloadRef = useRef(reload)
  useEffect(() => {
    reloadRef.current = reload
  })

  /** Take over the server's new version, unless someone else changed what is edited here. */
  const adopt = (handoff: Handoff) => {
    if (!sameContent(savedRef.current.handoff, handoff)) setConflict(true)
    else setSaved({ handoff, rows: savedRef.current.rows })
  }

  const refresh = async () => {
    try {
      adopt(await api.getHandoff(id))
      stale.current = false
      return true
    } catch {
      return false
    }
  }

  const runCheck = async () => {
    setChecking(true)
    try {
      const result = await api.checkReadiness(id)
      // The version to send is the one the findings are about.
      const handoff = await api.getHandoff(id)
      // Someone else changed it, perhaps only a task: show the tasks this version has.
      if (handoff.version !== savedRef.current.handoff.version) await reloadRef.current()
      adopt(handoff)
      const { version, facts } = handoff
      // Taken now: by the time of a click the facts may have new ids.
      setFindings({ ...result, version, facts, rowKeys: rowKeys(facts, savedRef.current.rows) })
      setCheckError('')
    } catch (error) {
      setCheckError(errorMessage(error))
    }
    setChecking(false)
  }

  const scheduleCheck = () => {
    if (!alive.current) return
    const mine = ++checks.current
    void enqueue(async () => {
      // A later request for a check covers this one.
      if (mine !== checks.current) return
      if (lockedRef.current) setChecking(false)
      else await runCheck()
    })
  }

  /** True if an open check is why the write was refused. */
  const lock = (error: unknown) => {
    const checkId = lockedCheckId(error)
    if (checkId) setLockedBy(checkId)
    return !!checkId
  }

  /** A write went through, so the check is over: send what has waited. */
  const unlock = () => {
    if (!lockedRef.current) return
    setLockedBy(null)
    setFailure('')
    void enqueue(save)
  }

  const fail = (message: string) => {
    setFailure(message)
    // The page is gone, so say it where it can still be seen.
    if (message && !alive.current) {
      addToast(
        'A change to the draft was not saved. Open the draft to check it.',
        'error',
        LOST_MS,
      )
    }
  }

  const save = async () => {
    if (conflictRef.current) return
    // Leaving the page tries once more, to say that something was not saved.
    if (lockedRef.current && alive.current) return
    if (stale.current && !(await refresh())) return fail('Cannot reach the server.')
    const { changes, problems, incomplete } = planSave(
      committedRef.current,
      savedRef.current,
      Date.now(),
    )
    if (!alive.current && (incomplete.length || Object.keys(problems).length)) {
      addToast(
        'Part of the draft was not saved, because an entry or a field was not complete.',
        'error',
        LOST_MS,
      )
    }
    let problem = ''
    let written = false
    for (const { change, rows } of changes) {
      try {
        const handoff = await draftWrites.updateHandoff(id, {
          expected_version: savedRef.current.handoff.version,
          ...change,
        })
        setSaved({ handoff, rows: rows ?? savedRef.current.rows })
        written = true
        setLockedBy(null)
        // The draft's tasks move to the new receiver.
        if (change.assigned_to) await reloadRef.current()
      } catch (error) {
        if (isVersionConflict(error)) {
          setConflict(true)
          return fail('Someone else changed this draft.')
        }
        // Nothing further is sent or read: the rest would be refused too.
        if (lock(error)) return fail(LOCKED_SAVE)
        problem = errorMessage(error)
      }
    }
    fail(problem)
    if (written) {
      setSavedAt(Date.now())
      scheduleCheck()
    }
  }

  // With nothing to write, nothing is read either: a task or the sending that was
  // refused is done again by its own button.
  const retry = () => {
    setLockedBy(null)
    setFailure('')
    void enqueue(save)
  }

  const set = <K extends keyof DraftValues>(field: K, value: DraftValues[K]) =>
    setValues({ ...valuesRef.current, [field]: value })

  const commit = (field: keyof DraftValues) => {
    setCommitted({ ...committedRef.current, [field]: valuesRef.current[field] })
    // While locked it waits for "Save again".
    void enqueue(save)
  }

  const choose = <K extends keyof DraftValues>(field: K, value: DraftValues[K]) => {
    set(field, value)
    commit(field)
  }

  /** Save all that is on screen. True if nothing typed in a field is left behind. */
  const settle = () => {
    setCommitted(valuesRef.current)
    return enqueue(async () => {
      await save()
      if (conflictRef.current || lockedRef.current) return false
      return !isUnsaved(planSave(valuesRef.current, savedRef.current, Date.now()))
    })
  }

  /** A task changes the handoff's version: read it before anything else is sent. */
  const writeTask = (request: () => Promise<unknown>) =>
    enqueue(async () => {
      let refused = false
      try {
        await request()
        unlock()
      } catch (error) {
        refused = lock(error)
        throw error
      } finally {
        if (!refused) {
          stale.current = true
          await refresh()
        }
      }
    })

  const afterTask = async () => {
    await enqueue(async () => {
      if (!lockedRef.current) await reloadRef.current()
    })
    scheduleCheck()
  }

  const send = (acknowledgements: Acknowledgement[], version: number, items: HandoffItem[]) =>
    enqueue(async () => {
      try {
        await draftWrites.submit(id, acknowledgements, version)
        setLockedBy(null)
        return ''
      } catch (error) {
        if (lock(error)) return LOCKED_SAVE
        if (isVersionConflict(error)) return 'Someone else changed this draft. It was not sent.'
        return errorMessage(error, items)
      }
    })

  useEffect(() => {
    // After the tasks have arrived: a finding about one is shown with its title.
    if (itemsArrived) scheduleCheck()
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [itemsArrived])

  useEffect(() => {
    alive.current = true
    return () => {
      alive.current = false
      // Leaving the page does not take the focus out of a field first.
      // eslint-disable-next-line react-hooks/exhaustive-deps -- wanted as it is now
      setCommitted(valuesRef.current)
      void enqueue(save)
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [])

  /** One of the page's own writes: refused by a check, it keeps the page. */
  const answerQuestion = (questionId: string, text: string) =>
    enqueue(async () => {
      try {
        await draftWrites.answerQuestion(id, questionId, { text })
        unlock()
      } catch (error) {
        lock(error)
        throw error
      }
    })

  /** Reload after an answer, unless that would leave the page. */
  const reloadAnswered = async () => {
    if (!lockedRef.current) await reloadRef.current()
  }

  return {
    settle,
    answerQuestion,
    reloadAnswered,
    values,
    committed,
    saved,
    conflict,
    lockedBy,
    failure,
    savedAt,
    findings,
    checking,
    checkError,
    set,
    commit,
    choose,
    retry,
    scheduleCheck,
    writeTask,
    afterTask,
    send,
  }
}

const SECTIONS = [
  ['patient', 'Patient and receiver'],
  ['summary', 'Summary'],
  ['allergies', 'Allergies'],
  ['medications', 'Medication changes'],
  ['contingency', 'Contingency plan'],
  ['tasks', 'Tasks'],
  ['notes', 'Notes'],
  ['send', 'Check and send'],
] as const

type SectionId = (typeof SECTIONS)[number][0]

const Section: React.FC<{ id: SectionId; children: React.ReactNode }> = ({ id, children }) => (
  <section id={id} aria-labelledby={`${id}-title`} className="panel space-y-4">
    <h2 id={`${id}-title`} className="text-lg">
      {SECTIONS.find(([key]) => key === id)![1]}
    </h2>
    {children}
  </section>
)

const NOTES = [
  { name: 'pending_tests', label: 'Notes on pending tests', max: 1000 },
  { name: 'medication_changes', label: 'Notes on medication changes', max: 1000 },
  { name: 'additional_notes', label: 'Additional notes', max: 2000 },
] as const

const EMPTY = {
  ALLERGY: 'No allergy entries.',
  MEDICATION: 'No medication changes.',
  CONTINGENCY: 'No contingency plan.',
}

const Draft: React.FC<DraftProps & { onNewest: (handoff: Handoff) => void }> = ({
  handoff,
  items,
  itemsError,
  questions,
  questionsError,
  user,
  reload,
  onNewest,
  shift,
}) => {
  const draft = useAutosave(handoff, reload, !!items || !!itemsError)
  const { values, committed, saved, conflict, lockedBy, failure, findings } = draft
  const { addToast } = useToast()
  const now = useNow()
  const { run, busy } = useRun(draft.afterTask, (error) =>
    lockedCheckId(error) ? LOCKED_SAVE : errorMessage(error, items),
  )
  const answering = useRun(draft.reloadAnswered, (error) => {
    if (lockedCheckId(error)) return LOCKED_SAVE
    const gone = answeredElsewhere(error)
    if (gone) addToast(gone, 'warning')
    return gone || errorMessage(error)
  })
  const [dialog, setDialog] = useState<{ item?: HandoffItem } | null>(null)
  const [picking, setPicking] = useState(false)
  const receiverField = useRef<HTMLDivElement>(null)
  const allergyField = useRef<HTMLDivElement>(null)

  // The button that was pressed is gone: go to what took its place.
  useEffect(() => {
    if (picking) receiverField.current?.querySelector('input')?.focus()
  }, [picking])
  const [picked, setPicked] = useState<PickedUser | null>(null)
  const [sending, setSending] = useState(false)
  const [leaving, setLeaving] = useState(false)
  const [stays, setStays] = useState('')
  const navigate = useNavigate()
  const page = useRef<HTMLDivElement>(null)
  const here = useRef(true)
  useEffect(() => {
    here.current = true
    return () => {
      here.current = false
    }
  }, [])
  // The receiver stays put unless the handover is known to have ended or let this one go.
  const inShift = !!handoff.session_id && !(shift && (shift.ended_at || !shift.holds))
  const [loadError, setLoadError] = useState('')

  const plan = planSave(committed, saved, now)
  const live = planSave(values, saved, now)
  const unsaved = isUnsaved(live)

  useEffect(() => {
    if (!unsaved) return
    const warn = (event: BeforeUnloadEvent) => event.preventDefault()
    window.addEventListener('beforeunload', warn)
    return () => window.removeEventListener('beforeunload', warn)
  }, [unsaved])

  const status = lockedBy
    ? 'Not saved: a check is open.'
    : failure
      ? `Not saved: ${failure}`
      : conflict
        ? 'Not saved: someone else changed this draft.'
        : plan.changes.length
          ? 'Saving...'
          : isUnsaved(plan)
            ? 'Not saved: see the message beside the field.'
            : savedText(draft.savedAt)

  const blocked = conflict
    ? 'Someone else changed this draft. Load the newest version first.'
    : lockedBy
      ? 'You have a check open for this patient. Finish it, then save again.'
      : failure
        ? 'A change is not saved.'
        : unsaved
          ? plan.changes.length
            ? 'Waiting for the changes to be saved.'
            : 'Something typed is not saved. It is saved when you leave the field, if it is complete.'
          : draft.checkError
            ? 'The draft could not be checked.'
            : draft.checking || findings?.version !== saved.handoff.version
              ? 'Checking the draft...'
              : !items
                ? 'The tasks could not be loaded.'
                : findings.blocks.length
                  ? 'Fix the problems listed at the top first.'
                  : busy
                    ? 'Waiting for the task to be saved.'
                    : ''

  const loadNewest = async () => {
    try {
      const newest = await api.getHandoff(handoff.id)
      await reload()
      onNewest(newest)
    } catch (error) {
      setLoadError(errorMessage(error))
    }
  }

  const send = async (acknowledgements: Acknowledgement[], version: number) => {
    setSending(true)
    const problem = await draft.send(acknowledgements, version, items ?? [])
    if (!problem) {
      addToast('Sent for review', 'success')
      await reload()
    } else draft.scheduleCheck()
    setSending(false)
    return problem
  }

  /**
   * To the list, or with no address to the next patient, once all typed is saved. The
   * next one is picked afresh: a severity set here moves the patient in the list.
   */
  const leave = async (to?: string) => {
    if (leaving || sending) return
    setStays('')
    // What saves itself is covered below. A reason or an answer is kept only when sent.
    const unsent = [
      ...page.current!.querySelectorAll<HTMLTextAreaElement>('[data-unsent] textarea'),
    ].find((box) => box.value.trim())
    if (unsent) {
      unsent.focus()
      setStays('Something you typed here is not sent yet. Send it or clear it first.')
      return
    }
    setLeaving(true)
    const saved = await draft.settle()
    if (!here.current) return
    let problem = 'This page stays open: something typed is not saved. See the line at the top.'
    if (saved) {
      try {
        if (!to) {
          const fresh = await api.getShiftSession(shift!.id, { keepPageOnLock: true })
          const next = nextPatient(fresh, user.id, handoff.id)
          if (!next) addToast('No other draft is left', 'info')
          to = next ? `/handoffs/${next}` : `/shifts/${shift!.id}`
        }
        if (here.current) navigate(to)
        return
      } catch (error) {
        problem = `Saved, but the next patient could not be read. ${errorMessage(error)}`
      }
    }
    setLeaving(false)
    setStays(problem)
  }

  const closeDialog = () => setDialog(null)
  const saveTask = async (request: () => Promise<unknown>, success: string) => {
    const problem = await run('task', () => draft.writeTask(request), success)
    if (!problem) closeDialog()
    return problem
  }

  const problem = (field: DraftField) => plan.problems[field]
  /** What a text control needs to save itself when it is left. */
  const text = (field: DraftField) => ({
    className: 'input-base',
    value: values[field],
    'aria-invalid': !!problem(field),
    onChange: (e: React.ChangeEvent<HTMLInputElement | HTMLTextAreaElement>) =>
      draft.set(field, e.target.value),
    onBlur: () => draft.commit(field),
  })

  const facts = (kind: (typeof FACT_GROUPS)[number]['kind']) => {
    const group = FACT_GROUPS.find((g) => g.kind === kind)!
    return (
      <FactRows
        name={kind}
        noun={group.noun}
        empty={EMPTY[kind]}
        columns={group.columns}
        rows={values.rows[kind]}
        incomplete={plan.incomplete}
        onChange={(rows) => draft.set('rows', { ...values.rows, [kind]: rows })}
        onCommit={() => draft.commit('rows')}
      />
    )
  }

  const receiver: PickedUser =
    picked?.id === values.assigned_to
      ? picked
      : {
          id: saved.handoff.assigned_to,
          name: personName(saved.handoff.assigned_to_name),
          email: saved.handoff.assigned_to_email ?? '',
        }
  const { returned } = saved.handoff
  const allergyListed = values.rows.ALLERGY.some((row) => row.values.substance?.trim())

  // Above the fields while something waits for an answer. Keyed, so that moving keeps
  // what is being typed.
  const waiting = !!questions?.some((question) => question.answer === null)
  const conversation = (!!questionsError || !!questions?.length) && (
    <div key="questions" data-unsent>
      <Questions
        questions={questions}
        error={questionsError}
        onRetry={() => void draft.reloadAnswered()}
        disabled={!!answering.busy}
        // Already a draft, so there is nothing to send back.
        onAnswer={(questionId, text) =>
          answering.run('answer', () => draft.answerQuestion(questionId, text), 'Answer sent')
        }
      />
    </div>
  )

  const fields = (
    <div key="fields" className="grid gap-6 lg:grid-cols-[minmax(0,1fr)_12rem] lg:items-start">
      <fieldset disabled={sending || leaving} className="min-w-0 space-y-5">
        <Section id="patient">
          <p>
            Patient: <strong>{handoff.patient_name ?? 'Unknown'}</strong>
          </p>
          <div ref={receiverField} data-field="assigned_to" className="space-y-2">
            {picking && !inShift ? (
              <UserPicker
                label="Receiver"
                value={values.assigned_to ? receiver : null}
                excludeId={user.id}
                onChange={(next) => {
                  setPicked(next)
                  draft.choose('assigned_to', next?.id ?? '')
                }}
              />
            ) : (
              <div className="flex flex-wrap items-center justify-between gap-3">
                <p>
                  Receiver: <strong title={receiver.email}>{receiver.name}</strong>
                </p>
                {!inShift && (
                  <Button variant="secondary" size="sm" onClick={() => setPicking(true)}>
                    Change receiver
                  </Button>
                )}
              </div>
            )}
            {inShift && (
              <p className="text-sm text-muted">
                The receiver cannot be changed while the shift handover is open. Take the patient
                out of it first.
              </p>
            )}
            {problem('assigned_to') && (
              <p className="text-sm font-semibold text-unstable">{problem('assigned_to')}</p>
            )}
          </div>
        </Section>

        <Section id="summary">
          <div data-field="illness_severity">
            <SeverityChoice
              value={values.illness_severity}
              onChange={(value) => draft.choose('illness_severity', value)}
            />
          </div>
          <div data-field="diagnosis_summary">
            <Field
              label="Diagnosis summary"
              hint={problem('diagnosis_summary') ?? `${values.diagnosis_summary.length}/500`}
            >
              {(props) => (
                <textarea
                  {...props}
                  {...text('diagnosis_summary')}
                  rows={3}
                  maxLength={500}
                  required
                />
              )}
            </Field>
          </div>
          <div className="grid gap-4 sm:grid-cols-2">
            <Field label="Priority">
              {(props) => (
                <select
                  {...props}
                  className="input-base"
                  value={values.priority}
                  onChange={(e) => draft.choose('priority', e.target.value)}
                >
                  {Object.entries(PRIORITY_LABELS).map(([value, label]) => (
                    <option key={value} value={value}>
                      {label}
                    </option>
                  ))}
                </select>
              )}
            </Field>
            <div data-field="follow_up_deadline">
              <Field
                label="Follow-up deadline"
                hint={problem('follow_up_deadline') ?? 'Your local time.'}
              >
                {(props) => (
                  <input
                    {...props}
                    {...text('follow_up_deadline')}
                    type="datetime-local"
                    max={MAX_LOCAL_INPUT}
                    required
                  />
                )}
              </Field>
            </div>
          </div>
        </Section>

        <Section id="allergies">
          <div ref={allergyField} data-field="allergy_status">
            <Field label="Allergy status">
              {(props) => (
                <select
                  {...props}
                  className="input-base"
                  value={values.allergy_status}
                  onChange={(e) => draft.choose('allergy_status', e.target.value)}
                >
                  {Object.entries(ALLERGY_STATUS_LABELS).map(([value, label]) => (
                    <option key={value} value={value}>
                      {label}
                    </option>
                  ))}
                </select>
              )}
            </Field>
          </div>
          {facts('ALLERGY')}
          {allergyListed && values.allergy_status !== 'HAS_ALLERGIES' && (
            <Note kind="info" title="An allergy is listed">
              <p>
                The status says "
                {ALLERGY_STATUS_LABELS[values.allergy_status as Handoff['allergy_status']]}".
              </p>
              <Button
                variant="secondary"
                size="sm"
                onClick={() => {
                  draft.choose('allergy_status', 'HAS_ALLERGIES')
                  allergyField.current?.querySelector('select')?.focus()
                }}
              >
                Set the status to "{ALLERGY_STATUS_LABELS.HAS_ALLERGIES}"
              </Button>
            </Note>
          )}
        </Section>

        <Section id="medications">{facts('MEDICATION')}</Section>
        <Section id="contingency">{facts('CONTINGENCY')}</Section>

        <Section id="tasks">
          <ErrorMessage message={itemsError} quiet />
          {!items && !itemsError && <p className="text-muted">Loading tasks...</p>}
          {items?.length === 0 && <p className="text-muted">No tasks.</p>}
          <ul className="divide-y divide-line">
            {items?.map((item) => (
              <li
                key={item.id}
                className="flex flex-wrap items-center justify-between gap-3 py-3"
              >
                <div className="min-w-0 flex-1 break-words">
                  <h3>{item.title}</h3>
                  {item.description && <p className="whitespace-pre-line">{item.description}</p>}
                  <p className="flex flex-wrap gap-x-4 text-sm text-muted">
                    <span>{ITEM_TYPE_LABELS[item.item_type]}</span>
                    {item.due_date ? (
                      <>
                        <span>{formatDateTime(item.due_date)}</span>
                        <Due value={item.due_date} now={now} beside />
                      </>
                    ) : (
                      <span>No due date</span>
                    )}
                    <span title={item.owner_email ?? undefined}>
                      Owner: {personName(item.owner_name)}
                    </span>
                  </p>
                  {item.transfer_note && (
                    <p className="text-sm">Note from the receiver: {item.transfer_note}</p>
                  )}
                </div>
                <span data-field={`item-${item.id}`}>
                  <Button
                    variant="secondary"
                    size="sm"
                    disabled={!!busy}
                    aria-label={`Edit task ${item.title}`}
                    onClick={() => setDialog({ item })}
                  >
                    Edit
                  </Button>
                </span>
              </li>
            ))}
          </ul>
          <span data-field="add-task" className="inline-block">
            <Button
              variant="secondary"
              size="sm"
              disabled={!!busy}
              onClick={() => setDialog({})}
            >
              Add task
            </Button>
          </span>
        </Section>

        <Section id="notes">
          {NOTES.map(({ name, label, max }) => (
            <div key={name} data-field={name}>
              <Field label={label}>
                {(props) => (
                  <textarea {...props} {...text(name)} rows={2} maxLength={max} />
                )}
              </Field>
            </div>
          ))}
        </Section>

        <Section id="send">
          <div data-unsent>
            <SubmitPanel
              findings={findings}
              items={items ?? []}
              blocked={blocked}
              sending={sending}
              onSubmit={send}
            />
          </div>
        </Section>
      </fieldset>

      <nav aria-label="Sections of the draft" className="sticky top-20 hidden lg:block">
        <ul>
          {SECTIONS.map(([id, title]) => (
            <li key={id}>
              <a href={`#${id}`} className="link flex min-h-11 items-center">
                {title}
              </a>
            </li>
          ))}
        </ul>
      </nav>
    </div>
  )

  return (
    <Layout
      title="Draft handoff"
      back={{ to: '/handoffs', label: 'Handoffs' }}
      banner={
        <div className="sticky top-0 z-20 space-y-2 border-b border-line bg-surface px-4 py-2 sm:px-6 lg:px-8">
          <div className="flex min-h-11 flex-wrap items-center gap-3">
            <p role="status" className="min-w-0 break-words">
              {status}
            </p>
            {failure && !conflict && !lockedBy && (
              <Button variant="secondary" size="sm" onClick={draft.retry}>
                Try again
              </Button>
            )}
          </div>
          {lockedBy && <LockedNote checkId={lockedBy} onRetry={draft.retry} />}
          {conflict && (
            <Note kind="stop" title="Someone else changed this draft">
              <p>
                What you typed is still here, but it is not saved. Loading the newest version
                replaces it: copy anything you need first.
              </p>
              <Button variant="secondary" size="sm" onClick={() => void loadNewest()}>
                Load the newest version
              </Button>
              <ErrorMessage message={loadError} />
            </Note>
          )}
        </div>
      }
    >
      <div ref={page} className="space-y-5">
        <PageHeading>{handoff.patient_name ?? 'Draft handoff'}</PageHeading>
        {shift?.holds && (
          <div className="space-y-2">
            <ShiftLine shift={shift} onBack={(to) => void leave(to)}>
              {!shift.ended_at && shift.sender_id === user.id && (
                <Button variant="secondary" isLoading={leaving} onClick={() => void leave()}>
                  Save and next
                </Button>
              )}
            </ShiftLine>
            {stays && (
              <p role="alert" className="font-semibold text-unstable">
                {stays}
              </p>
            )}
          </div>
        )}
        {returned && (
          <Note kind="warn" title="Returned to you">
            <p className="whitespace-pre-line">{returned.reason}</p>
            <p className="text-sm">
              By <span title={returned.by_email ?? undefined}>{personName(returned.by_name)}</span>,{' '}
              {formatDateTime(returned.at)}
            </p>
          </Note>
        )}
        <FindingsSummary
          findings={findings}
          items={items ?? []}
          error={draft.checkError}
          onRetry={draft.scheduleCheck}
        />

        {waiting ? [conversation, fields] : [fields, conversation]}
      </div>

      <Modal
        isOpen={!!dialog}
        onClose={closeDialog}
        title={dialog?.item ? 'Edit task' : 'Add task'}
      >
        {/* The banner is out of reach behind the dialog. Saving in the dialog tries again. */}
        {lockedBy && (
          <div className="mb-4">
            <LockedNote checkId={lockedBy} />
          </div>
        )}
        {dialog?.item ? (
          <ItemForm
            item={dialog.item}
            onCancel={closeDialog}
            onSave={(changes) => {
              const item = dialog.item!
              return saveTask(
                () => draftWrites.editItem(handoff.id, item.id, changes, item.version),
                'Task corrected',
              )
            }}
          />
        ) : (
          <ItemForm
            onCancel={closeDialog}
            onAdd={(item) => saveTask(() => draftWrites.addItem(handoff.id, item), 'Task added')}
          />
        )}
      </Modal>
    </Layout>
  )
}

/** The status line when nothing is waiting to be saved. */
function savedText(time: number) {
  if (!time) return 'Each field is saved when you leave it.'
  return `Saved at ${new Date(time).toTimeString().slice(0, 5)}`
}
