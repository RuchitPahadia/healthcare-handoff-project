// What the receiver enters on a check question, and the body it is sent as.
import type { AnswerBody, AnswerType } from '../types'

/** For fields where the browser or the keyboard must not suggest or change anything. */
export const AS_TYPED = {
  autoComplete: 'off',
  autoCorrect: 'off',
  autoCapitalize: 'off',
  spellCheck: false,
} as const

/** The same words for every question of a type, so that they say nothing about the answer. */
export const HINTS = {
  NAME: 'Type one name as you read it. If more than one fits, any of them counts. Capital letters do not matter, and neither does one wrong letter in a longer name.',
  DOSE: 'Type the number and choose its unit.',
  TIME: 'Within 30 minutes counts as right.',
  PERSON: 'Search, then choose one person.',
}

/** The inputs as they stand. Only those of the question's type are read. */
export interface AnswerDraft {
  option: string
  text: string
  amount: string
  unit: string
  time: string
  userId: string
}

export const EMPTY_ANSWER: AnswerDraft = {
  option: '',
  text: '',
  amount: '',
  unit: '',
  time: '',
  userId: '',
}

/** What is still missing, or '' if the answer can be sent. */
export function answerProblem(type: AnswerType, draft: AnswerDraft): string {
  switch (type) {
    case 'CHOICE':
      return draft.option ? '' : 'Choose one answer.'
    case 'NAME':
      return draft.text.trim() ? '' : 'Type a name, or choose "I am not sure".'
    case 'DOSE':
      if (!draft.amount.trim()) return 'Type the amount, or choose "I am not sure".'
      return draft.unit ? '' : 'Choose a unit.'
    case 'TIME':
      return draft.time ? '' : 'Enter both the date and the time, or choose "I am not sure".'
    case 'PERSON':
      return draft.userId ? '' : 'Choose a person, or choose "I am not sure".'
  }
}

/** The body for the server, else null. Whether an amount can be read is the server's to say. */
export function answerBody(type: AnswerType, draft: AnswerDraft): AnswerBody | null {
  if (answerProblem(type, draft)) return null
  switch (type) {
    case 'CHOICE':
      return { option_id: draft.option }
    case 'NAME':
      return { text: draft.text.trim() }
    case 'DOSE':
      return { amount: draft.amount.trim(), unit: draft.unit }
    case 'TIME':
      // As the picker gives it, without an offset: the server reads it in the check's zone.
      return { local_time: draft.time }
    case 'PERSON':
      return { user_id: draft.userId }
  }
}
