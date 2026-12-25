// The calls of study mode. The server knows whose session is open and at which step it is;
// a page only says which step it shows, and is refused if that one is over.
import { get, post } from '../api/client'
import type { AnswerBody, Check, CheckAnswer, Handoff, HandoffItem } from '../types'
import { browserTimeZone } from '../utils/format'

export type Condition = 'N' | 'C' | 'R'
export type StopReason = 'NOT_GIVEN' | 'PARTICIPANT' | 'TIME' | 'TECHNICAL'

export interface ShownHandoff {
  handoff: Handoff
  items: HandoffItem[]
  patient: { name: string; mrn: string; date_of_birth: string }
}

export interface Slip {
  patient: string
  question: string
  sent: string
  record: string
}

interface Place {
  participant: number
  step: number
  steps: number
}

interface CasePlace extends Place {
  practice: boolean
  condition: Condition
  number: number
  of: number
}

/** What the page may know now. */
export type Now = { conditions: number } & (
  | { screen: 'START' }
  | (CasePlace & { screen: 'READY' })
  | (CasePlace & { screen: 'CHECK' })
  | (CasePlace & { screen: 'ACCEPT' })
  | (CasePlace & { screen: 'READ'; shown: ShownHandoff; attempts_left: number | null })
  | (Place & { screen: 'BREAK'; seconds_left: number })
  | (Place & {
      screen: 'RECALL'
      number: number
      of: number
      patient_name: string
      questions: string[]
    })
  | (Place & { screen: 'RATINGS' })
  | { screen: 'END'; participant: number; stopped: boolean; slips: Slip[] }
)

export type Screen<S extends Now['screen']> = Extract<Now, { screen: S }>

export interface Ratings {
  demanding: number | null
  annoying: number | null
  would_use: number | null
}

export const CONSENT_FORM = '/api/study/consent-form'

export const study = {
  now: () => get<Now>('/study/now'),
  start: (participant: number, yearOfStudy: number | null) =>
    post<Now>('/study/start', {
      participant,
      consent: true,
      year_of_study: yearOfStudy,
      timezone: browserTimeZone(),
    }),
  open: (step: number) => post<Now>('/study/open', { step }),
  accept: (step: number, saidBack = false) =>
    post<Now>('/study/accept', { step, said_back: saidBack }),
  override: (step: number, reason: string) => post<Now>('/study/override', { step, reason }),
  startCheck: (step: number) => post<Check>('/study/check', { step }),
  getCheck: () => get<Check>('/study/check'),
  answerCheck: (questionId: string, answer: AnswerBody) =>
    post<CheckAnswer>('/study/check/answers', { question_id: questionId, ...answer }),
  reopenCheck: (step: number) => post<Check>('/study/check/reopen', { step }),
  endBreak: (step: number) => post<Now>('/study/end-break', { step }),
  recall: (step: number, answers: string[]) => post<Now>('/study/recall', { step, answers }),
  ratings: (step: number, ratings: Ratings) => post<Now>('/study/ratings', { step, ...ratings }),
  stop: (reason: StopReason) => post<Now>('/study/stop', { reason }),
  close: () => post<Now>('/study/close'),
}
