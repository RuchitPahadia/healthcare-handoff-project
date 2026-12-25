import React, { useCallback, useEffect, useRef, useState } from 'react'
import { Printer } from 'lucide-react'
import { useNavigate, useParams } from 'react-router-dom'
import { api, leaveForCheck } from '../api/client'
import { answeredElsewhere, errorMessage } from '../api/errors'
import { Button } from '../components/common/Button'
import { ErrorMessage } from '../components/common/ErrorMessage'
import { Layout } from '../components/common/Layout'
import { Modal } from '../components/common/Modal'
import { Status } from '../components/common/Tags'
import { CustodyBar } from '../components/handoffs/CustodyBar'
import { HandoffContent } from '../components/handoffs/HandoffContent'
import { HandoffNotices } from '../components/handoffs/HandoffNotices'
import { ItemForm } from '../components/handoffs/ItemForm'
import { OverrideButton } from '../components/handoffs/OverrideButton'
import { PatientLine } from '../components/handoffs/PatientLine'
import { AskSender, Questions } from '../components/handoffs/Questions'
import { ReasonForm } from '../components/handoffs/ReasonForm'
import { ReassignForm } from '../components/handoffs/ReassignForm'
import { ReceiverSteps } from '../components/handoffs/ReceiverSteps'
import { TaskCard } from '../components/handoffs/TaskCard'
import { ShiftLine } from '../components/shifts/ShiftLine'
import { useAuth } from '../hooks/useAuth'
import { useNow } from '../hooks/useNow'
import { useReloadOnCheck } from '../hooks/useReloadOnCheck'
import { useResource } from '../hooks/useResource'
import { shiftPlace, useShift } from '../hooks/useShift'
import { useToast } from '../hooks/useToast'
import { useRun } from '../hooks/useRun'
import type { Handoff, User } from '../types'
import { formatDateTime } from '../utils/format'
import { ownName, personName } from '../utils/people'
import { handoffPermissions, type HandoffPermissions } from '../utils/permissions'
import { nextPatient } from '../utils/shift'
import { UNSENT, unsentBox } from '../utils/unsent'
import { DraftPage } from './DraftPage'

type Dialog = 'item' | 'return' | 'escalate' | 'resolve' | null

const BACK = { to: '/handoffs', label: 'Handoffs' }

export const HandoffDetailPage: React.FC = () => {
  const { id } = useParams<{ id: string }>()
  const { user } = useAuth()
  // A new handoff starts with fresh state.
  return <HandoffDetail key={id} id={id!} user={user!} />
}

/** What the page's one filled button does now, if anything. */
interface MainAction {
  label: string
  run: () => void
  /** Why it cannot be pressed yet. */
  blocked?: string
  describedBy?: string
}

const HandoffDetail: React.FC<{ id: string; user: User }> = ({ id, user }) => {
  // The handoff first: the rest is asked for only once it is known that it may be opened.
  const load = useCallback(async () => {
    const handoff = await api.getHandoff(id)
    const [tasks, asked] = await Promise.all([
      api.listItems(id).then(
        ({ items }) => ({ items, itemsError: '' }),
        (failure) => ({ items: undefined, itemsError: errorMessage(failure) }),
      ),
      api.listQuestions(id).then(
        ({ items }) => ({ questions: items, questionsError: '' }),
        (failure) => ({ questions: undefined, questionsError: errorMessage(failure) }),
      ),
    ])
    return { handoff, ...tasks, ...asked }
  }, [id])
  const { data, error: loadError, isLoading, reload } = useResource(load)
  const [dialog, setDialog] = useState<Dialog>(null)
  const [starting, setStarting] = useState(false)
  const [error, setError] = useState('')

  // A refusal may name tasks: read their titles afresh.
  const explain = async (failure: unknown) => {
    const fresh = await api.listItems(id).catch(() => null)
    return errorMessage(failure, fresh?.items)
  }
  const { run: write, busy: writing } = useRun(reload, explain)
  const busy = starting ? 'check' : writing
  // On its own: asking or answering never holds up the check, a decision or accepting.
  const { addToast } = useToast()
  const { run: converse, busy: conversing } = useRun(reload, (failure) => {
    const gone = answeredElsewhere(failure)
    if (gone) addToast(gone, 'warning')
    return gone || errorMessage(failure)
  })

  const run = (name: string, request: () => Promise<unknown>, success: string) => {
    setError('')
    return write(name, request, success)
  }

  const act = async (name: string, request: () => Promise<unknown>, success: string) =>
    setError(await run(name, request, success))

  // Not through run(): nothing of the handoff may be loaded once the check is open.
  const startCheck = async () => {
    if (busy) return
    setStarting(true)
    setError('')
    try {
      leaveForCheck((await api.startCheck(id)).id)
    } catch (err) {
      setError(errorMessage(err))
      await reload()
      setStarting(false)
    }
  }

  useReloadOnCheck(!data || !handoffPermissions(data.handoff, user).edit)
  const shift = useShift(data?.handoff)
  const navigate = useNavigate()
  const page = useRef<HTMLDivElement>(null)

  // Accepting inside a shift handover: on to the next patient, once its button is there.
  const statusSeen = useRef<string>(undefined)
  const toNext = useRef(false)
  const nextButton = useRef<HTMLSpanElement>(null)
  useEffect(() => {
    const status = data?.handoff.status
    if (statusSeen.current === 'PENDING_REVIEW' && status === 'ACCEPTED') toNext.current = true
    statusSeen.current = status
    const button = nextButton.current?.querySelector('button')
    if (!toNext.current || !button) return
    toNext.current = false
    // After the dialog of an override has closed and the focus was put back.
    setTimeout(() => button.focus())
  })

  if (!data) {
    return (
      <Layout title="Handoff" back={BACK}>
        {isLoading ? <p className="text-muted">Loading...</p> : <ErrorMessage message={loadError} />}
      </Layout>
    )
  }

  const { handoff, items, itemsError, questions, questionsError } = data
  const can = handoffPermissions(handoff, user)
  if (can.edit) {
    return (
      <DraftPage
        handoff={handoff}
        items={items}
        itemsError={itemsError}
        questions={questions}
        questionsError={questionsError}
        user={user}
        reload={reload}
        shift={shift}
      />
    )
  }

  const { version } = handoff
  const close = () => setDialog(null)

  /** For forms in a dialog: close it on success, otherwise hand back the error. */
  const runInDialog = async (name: string, request: () => Promise<unknown>, success: string) => {
    const failure = await run(name, request, success)
    if (!failure) close()
    return failure
  }

  const offered = (items ?? []).filter((i) => i.proposed_to === user.id)
  const undecided = offered.filter((i) => i.transfer_state === 'PROPOSED' && !i.pending_decision)
  // Read out by the message at the bottom of the screen.
  const taken = `You are now responsible for ${handoff.patient_name ?? 'this patient'}`

  let main: MainAction | null = null
  if (can.review && items) {
    if (handoff.check.passed) {
      main = {
        label: 'Accept handoff',
        run: () => void act('accept', () => api.accept(id, version), taken),
        blocked: undecided.length ? `Decide ${undecided.length} task(s) first.` : undefined,
      }
    } else if (handoff.check.open_check_id) {
      const checkId = handoff.check.open_check_id
      main = { label: 'Continue your check', run: () => leaveForCheck(checkId) }
    } else if (handoff.check.attempts_left > 0) {
      main = {
        label: 'Start the check',
        run: () => void startCheck(),
        describedBy: 'check-explain',
      }
    }
  } else if (can.complete) {
    main = {
      label: 'Complete handoff',
      run: () => void act('complete', () => api.complete(id, version), 'Handoff completed'),
    }
  } else if (can.resolve) {
    main = { label: 'Resolve escalation', run: () => setDialog('resolve') }
  }

  /** Nothing here saves itself: leaving would lose a question or a note not sent yet. */
  const maySetOff = () => {
    setError('')
    const box = unsentBox(page.current!)
    if (!box) return true
    setError(UNSENT)
    // After the message, which takes the focus when it appears.
    setTimeout(() => box.focus())
    return false
  }

  // Picked when pressed: the list may have moved on since this page was read.
  const openNext = async () => {
    if (!maySetOff()) return
    try {
      const fresh = await api.getShiftSession(shift!.id)
      const next = nextPatient(fresh, user.id, id)
      navigate(next ? `/handoffs/${next}` : `/shifts/${shift!.id}`)
    } catch (err) {
      setError(errorMessage(err))
    }
  }
  const hasNext = !!shift && !shift.ended_at && !!nextPatient(shift, user.id, id)
  // Once it is accepted, the next patient matters more than completing this one.
  const nextFirst = hasNext && can.complete

  const mainButton = main && (
    <Button
      variant={nextFirst ? 'secondary' : 'primary'}
      className="w-full"
      disabled={!!busy || !!main.blocked}
      aria-describedby={main.blocked ? 'main-blocked' : main.describedBy}
      onClick={main.run}
    >
      {main.label}
    </Button>
  )
  const overrideButton = can.override && (
    <OverrideButton
      disabled={!!busy}
      className="w-full"
      onSubmit={(reason) =>
        run(
          'override',
          () => api.override(id, reason, version),
          `${taken}, by emergency override`,
        )
      }
    />
  )
  const mayPrint = printAllowed(handoff, can)

  const ask = (text: string, factId?: string) =>
    converse('ask', () => api.askQuestion(id, text, factId), 'Question sent')

  // Above the content while something waits for an answer. Keyed, so that moving it
  // keeps what is being typed.
  const conversation = (!!questionsError || !!questions?.length || can.ask) && (
    <Questions
      key="questions"
      questions={questions}
      error={questionsError}
      onRetry={() => void reload()}
      disabled={!!conversing}
      onAsk={can.ask ? (text) => ask(text) : undefined}
      onAnswer={
        can.sender
          ? (questionId, text, changesContent) =>
              converse(
                'answer',
                () =>
                  api.answerQuestion(id, questionId, {
                    text,
                    changes_content: changesContent,
                  }),
                'Answer sent',
              )
          : undefined
      }
      offerChange={handoff.status === 'PENDING_REVIEW'}
    />
  )
  const waiting = !!questions?.some((question) => question.answer === null)
  const content = (
    <HandoffContent
      key="content"
      handoff={handoff}
      ask={
        can.ask
          ? (fact, name) => (
              <AskSender
                button="Ask about this"
                about={name}
                disabled={!!conversing}
                onAsk={(text) => ask(text, fact.id)}
              />
            )
          : undefined
      }
      items={items ?? []}
      tasks={
        <section
          aria-labelledby="tasks-title"
          className="border-t border-line py-5 last:pb-0 print:py-2"
        >
          <div className="mb-2 flex items-center justify-between gap-2">
            <h2 id="tasks-title" className="text-lg">
              Tasks
            </h2>
            {can.addItem && (
              <Button
                variant="secondary"
                size="sm"
                className="print:hidden"
                disabled={!!busy}
                onClick={() => setDialog('item')}
              >
                Add task
              </Button>
            )}
          </div>
          <ErrorMessage message={itemsError} quiet />
          {items?.length === 0 && <p className="text-muted">No tasks</p>}
          <ul className="-mx-4 divide-y divide-line sm:-mx-1">
            {items?.map((item) => (
              <TaskCard
                key={item.id}
                handoffId={id}
                handoff={handoff}
                item={item}
                user={user}
                disabled={!!busy}
                run={run}
              />
            ))}
          </ul>
        </section>
      }
    />
  )

  return (
    <Layout
      title="Handoff"
      back={BACK}
      {...shiftPlace(shift)}
      banner={
        <div className={mayPrint ? '' : 'print:hidden'}>
          <PatientLine handoff={handoff} />
        </div>
      }
      actionBar={
        (mainButton || overrideButton) && (
          <div className="flex flex-col gap-2 min-[26rem]:flex-row-reverse">
            {mainButton}
            {overrideButton}
          </div>
        )
      }
    >
      {!mayPrint && (
        <p className="hidden print:block">Printing is possible after you have accepted this handoff.</p>
      )}
      <div ref={page} className={`space-y-5 ${mayPrint ? '' : 'print:hidden'}`}>
        <PrintedBy name={ownName(user)} />
        <ErrorMessage message={error} />
        <ErrorMessage message={loadError} quiet />

        {shift?.holds && (
          <ShiftLine shift={shift} onBack={(to) => maySetOff() && navigate(to)}>
            {hasNext && (
              // The page's one filled button, if nothing else on it is.
              <span ref={nextButton}>
                <Button
                  variant={main && !nextFirst ? 'secondary' : 'primary'}
                  onClick={() => void openNext()}
                >
                  Next patient
                </Button>
              </span>
            )}
          </ShiftLine>
        )}

        <CustodyBar handoff={handoff} user={user} />
        <HandoffNotices handoff={handoff} />

        <div className="grid items-start gap-6 lg:grid-cols-[minmax(0,1fr)_20rem] print:block">
          <div className="min-w-0 space-y-5">
            {waiting ? [conversation, content] : [content, conversation]}
          </div>

          <aside
            aria-labelledby="side-title"
            className="panel space-y-5 lg:sticky lg:top-24 print:hidden"
          >
            <h2 id="side-title" className="text-lg">
              {can.review ? 'Accept this handoff' : 'This handoff'}
            </h2>
            {!can.review && <Status value={handoff.status} />}

            {can.review && items && (
              <ReceiverSteps
                handoff={handoff}
                offered={offered.length}
                undecided={undecided.length}
              />
            )}
            {!can.review && handoff.status === 'PENDING_REVIEW' && (
              <p className="break-words">
                Waiting for {personName(handoff.assigned_to_name)} to accept it.
                {handoff.sent_at && ` Sent ${formatDateTime(handoff.sent_at)}.`}
              </p>
            )}
            {(can.sender || can.admin) && !can.review && <CheckRecord handoff={handoff} />}

            {main && (
              <div className="space-y-2">
                <div className="hidden lg:block">{mainButton}</div>
                {main.blocked && (
                  <p id="main-blocked" className="text-sm">
                    {main.blocked}
                  </p>
                )}
              </div>
            )}
            {mayPrint && (
              <Button variant="secondary" className="w-full" onClick={() => window.print()}>
                <Printer size={20} aria-hidden="true" /> Print
              </Button>
            )}
            {/* Apart from the main button, so that it is not pressed by mistake. */}
            {overrideButton && <div className="hidden pt-4 lg:block">{overrideButton}</div>}

            {(can.returnToSender || can.escalate || can.reassign) && (
              <details>
                <summary className="flex min-h-11 items-center font-semibold text-accent">
                  Other actions
                </summary>
                <div className="space-y-2 pt-1">
                  {can.returnToSender && (
                    <Button
                      variant="secondary"
                      className="w-full"
                      disabled={!!busy}
                      onClick={() => setDialog('return')}
                    >
                      Return to sender
                    </Button>
                  )}
                  {can.escalate && (
                    <Button
                      variant="secondary"
                      className="w-full"
                      disabled={!!busy}
                      onClick={() => setDialog('escalate')}
                    >
                      Escalate
                    </Button>
                  )}
                  {can.reassign && (
                    <ReassignForm
                      label="Reassign to someone else (admin)"
                      disabled={!!busy}
                      onSubmit={(to, reason) =>
                        run(
                          'reassign',
                          () => api.reassignHandoff(id, to, reason, handoff.version),
                          'Responsibility and open tasks reassigned',
                        )
                      }
                    />
                  )}
                </div>
              </details>
            )}
          </aside>
        </div>
        <p className="hidden text-sm print:block">Synthetic data. Research prototype, not for clinical use.</p>
      </div>

      <Modal isOpen={dialog === 'item'} onClose={close} title="Add task">
        <ItemForm
          onCancel={close}
          onAdd={(item) => runInDialog('item', () => api.addItem(id, item), 'Task added')}
        />
      </Modal>

      <Modal isOpen={dialog === 'return'} onClose={close} title="Return to sender">
        <ReasonForm
          label="Reason for returning"
          intro="The handoff becomes a draft again, so that the sender can change it. Recorded decisions and any check are discarded."
          submitLabel="Return to sender"
          onCancel={close}
          onSubmit={(reason) =>
            runInDialog('return', () => api.returnToSender(id, reason), 'Handoff returned')
          }
        />
      </Modal>

      <Modal isOpen={dialog === 'escalate'} onClose={close} title="Escalate handoff">
        <ReasonForm
          label="Reason"
          submitLabel="Escalate"
          onCancel={close}
          onSubmit={(reason) =>
            runInDialog('escalate', () => api.escalate(id, reason), 'Handoff escalated')
          }
        />
      </Modal>

      <Modal isOpen={dialog === 'resolve'} onClose={close} title="Resolve escalation">
        <ReasonForm
          label="Action taken"
          submitLabel="Resolve"
          onCancel={close}
          onSubmit={(action) =>
            runInDialog(
              'resolve',
              () => api.resolveEscalation(id, action, version),
              'Escalation resolved',
            )
          }
        />
      </Modal>
    </Layout>
  )
}

/** The receiver may print only what they have accepted: paper would defeat the check. */
const printAllowed = (handoff: Handoff, can: HandoffPermissions) =>
  can.receiver ? !!handoff.accepted_at : can.sender || can.admin || can.responsible

const PrintedBy: React.FC<{ name: string }> = ({ name }) => {
  const now = useNow()
  return (
    <p className="hidden text-sm print:block">
      Printed {formatDateTime(new Date(now).toISOString())} by {name}
    </p>
  )
}

/** For the sender: checks that failed or were closed. */
const CheckRecord: React.FC<{ handoff: Handoff }> = ({ handoff: { check } }) => (
  <dl className="grid grid-cols-[minmax(0,1fr)_auto] gap-x-4 gap-y-1">
    <dt>Failed checks</dt>
    <dd className="font-semibold">{check.failed_count}</dd>
    <dt>Checks closed before the end</dt>
    <dd className="font-semibold">{check.void_count}</dd>
    <dt>Passed for the current content</dt>
    <dd className="font-semibold">{check.passed ? 'Yes' : 'No'}</dd>
  </dl>
)
