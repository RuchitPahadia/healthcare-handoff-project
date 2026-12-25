import axios, { type AxiosRequestConfig } from 'axios'
import type {
  Acknowledgement,
  AnswerBody,
  Check,
  CheckAnswer,
  Decision,
  MissedFacts,
  MyTasks,
  CreateHandoffRequest,
  CreateItemRequest,
  CreatePatientRequest,
  DemoPerson,
  Handoff,
  HandoffItem,
  HandoffList,
  HandoffQuery,
  History,
  ItemCollection,
  ItemStatus,
  LoginRequest,
  LoginResponse,
  Page,
  Patient,
  Question,
  ReadinessCheck,
  ShiftCandidate,
  ShiftSession,
  ShiftSessionPage,
  SignupRequest,
  UpdateHandoffRequest,
  User,
  UserSummary,
  Ward,
} from '../types'
import { browserTimeZone } from '../utils/format'
import { lockedCheckId } from './errors'
import { clearSession, getToken } from './session'

declare module 'axios' {
  interface AxiosRequestConfig {
    /** A 423 comes back to the caller instead of leaving for the check. */
    keepPageOnLock?: boolean
  }
}

// Arrays as status=A&status=B: axios would write status[]=, which the server ignores.
const http = axios.create({ baseURL: '/api', paramsSerializer: { indexes: null } })

/**
 * Go to an open check with a full page load, not a route change: that drops
 * everything of the locked handoff this page still holds in memory.
 */
export const leaveForCheck = (checkId: string) =>
  window.location.replace(`/checks/${encodeURIComponent(checkId)}`)

http.interceptors.request.use((config) => {
  const token = getToken()
  if (token) config.headers.Authorization = `Bearer ${token}`
  return config
})

http.interceptors.response.use(
  (response) => response,
  (error) => {
    // On the login page a 401 is a wrong password, or the last answer to a page that was
    // left by logging out. Loading the page again would wipe what it says.
    if (error.response?.status === 401 && window.location.pathname !== '/login') {
      clearSession()
      window.location.assign('/login')
    }
    const checkId = lockedCheckId(error)
    if (checkId && !error.config?.keepPageOnLock) {
      leaveForCheck(checkId)
      // Never settles: nothing may run on with the old page.
      return new Promise<never>(() => {})
    }
    return Promise.reject(error)
  },
)

export const get = <T>(url: string, params?: object, config?: AxiosRequestConfig) =>
  http.get<T>(url, { ...config, params }).then((res) => res.data)
export const post = <T>(url: string, body: object = {}, config?: AxiosRequestConfig) =>
  http.post<T>(url, body, config).then((res) => res.data)
const patch = <T>(url: string, body: object, config?: AxiosRequestConfig) =>
  http.patch<T>(url, body, config).then((res) => res.data)

interface Paging {
  limit?: number
  offset?: number
}

// The version the user was looking at; the server refuses the write if it moved on.
const at = (version: number) => ({ expected_version: version })
type Versioned = Pick<HandoffItem, 'id' | 'version'>

// What the draft page writes as well as other pages.
const writes = (config?: AxiosRequestConfig) => ({
  updateHandoff: (id: string, data: UpdateHandoffRequest) =>
    patch<Handoff>(`/handoffs/${id}`, data, config),
  submit: (id: string, acknowledgements: Acknowledgement[], version: number) =>
    post<Handoff>(`/handoffs/${id}/submit`, { acknowledgements, ...at(version) }, config),
  /** `changes_content` sends a handoff under review back to draft with the answer. */
  answerQuestion: (
    handoffId: string,
    questionId: string,
    data: { text: string; changes_content?: boolean },
  ) => post<Question>(`/handoffs/${handoffId}/questions/${questionId}/answer`, data, config),
  addItem: (handoffId: string, data: CreateItemRequest) =>
    post<HandoffItem>(`/handoffs/${handoffId}/items`, data, config),
  /** The sender, while the handoff is a draft. `version` is the task's. */
  editItem: (
    handoffId: string,
    itemId: string,
    changes: Partial<CreateItemRequest>,
    version: number,
  ) =>
    patch<HandoffItem>(
      `/handoffs/${handoffId}/items/${itemId}`,
      { ...changes, ...at(version) },
      config,
    ),
})

/**
 * For the draft page's own writes, and nothing else. Refused because of a check, they
 * keep the page: what the sender typed exists nowhere else, and they wrote it themselves.
 */
export const draftWrites = writes({ keepPageOnLock: true })

export const api = {
  ...writes(),
  login: (data: LoginRequest) => post<LoginResponse>('/auth/login', data),
  signup: (data: SignupRequest) => post<User>('/auth/signup', data),
  me: () => get<User>('/auth/me'),
  // Both exist only in the demo on this computer; anywhere else they answer 404.
  demoPeople: () => get<{ items: DemoPerson[] }>('/demo/people'),
  demoSignIn: (email: string) => post<LoginResponse>('/demo/sign-in', { email }),
  /** `ward`: only that ward's people, for its own people and admins. */
  listUsers: (params: Paging & { q?: string; ward?: string }) =>
    get<Page<UserSummary>>('/users', params),
  /** An admin only, like the three below. */
  setUserWard: (userId: string, wardId: string | null) =>
    patch<User>(`/users/${userId}`, { ward_id: wardId }),
  setPatientWard: (patientId: string, wardId: string | null) =>
    patch<Patient>(`/patients/${patientId}`, { ward_id: wardId }),
  listWards: () => get<{ items: Ward[] }>('/wards'),
  createWard: (name: string) => post<Ward>('/wards', { name }),

  shiftCandidates: (params: Paging & { q?: string }) =>
    get<Page<ShiftCandidate>>('/shift-sessions/candidates', params),
  listShiftSessions: (params: Paging & { open?: boolean }) =>
    get<Page<ShiftSession>>('/shift-sessions', params),
  /** The draft page asks with `keepPageOnLock`: nothing may take away what is typed. */
  getShiftSession: (id: string, config?: AxiosRequestConfig) =>
    get<ShiftSessionPage>(`/shift-sessions/${id}`, undefined, config),
  startShift: (receiverId: string, patientIds: string[]) =>
    post<ShiftSessionPage>('/shift-sessions', {
      receiver_id: receiverId,
      patient_ids: patientIds,
    }),
  addToShift: (id: string, patientIds: string[], version: number) =>
    post<ShiftSessionPage>(`/shift-sessions/${id}/patients`, {
      patient_ids: patientIds,
      ...at(version),
    }),
  takeOutOfShift: (id: string, handoffId: string, version: number) =>
    post<ShiftSessionPage>(`/shift-sessions/${id}/take-out`, {
      handoff_id: handoffId,
      ...at(version),
    }),
  endShift: (id: string, version: number) =>
    post<ShiftSessionPage>(`/shift-sessions/${id}/end`, at(version)),

  listPatients: (params: Paging & { q?: string }) => get<Page<Patient>>('/patients', params),
  getPatient: (id: string) => get<Patient>(`/patients/${id}`),
  createPatient: (data: CreatePatientRequest) => post<Patient>('/patients', data),

  listHandoffs: (params: HandoffQuery) => get<HandoffList>('/handoffs', params),
  getHandoff: (id: string) => get<Handoff>(`/handoffs/${id}`),
  getHistory: (id: string) => get<History>(`/handoffs/${id}/history`),
  createHandoff: (data: CreateHandoffRequest) => post<Handoff>('/handoffs', data),
  checkReadiness: (id: string) => post<ReadinessCheck>(`/handoffs/${id}/readiness-check`),
  returnToSender: (id: string, reason: string) =>
    post<Handoff>(`/handoffs/${id}/return`, { reason }),
  accept: (id: string, version: number) => post(`/handoffs/${id}/accept`, at(version)),
  /** `version` is left out on the check page, which may not load the handoff. */
  override: (id: string, reason: string, version?: number) =>
    post(`/handoffs/${id}/accept`, { override: true, reason, expected_version: version }),
  complete: (id: string, version: number) => post(`/handoffs/${id}/complete`, at(version)),
  // No version: an escalation must go through even if the handoff has just changed.
  escalate: (id: string, reason: string) => post(`/handoffs/${id}/escalate`, { reason }),
  resolveEscalation: (id: string, actionTaken: string, version: number) =>
    post(`/handoffs/${id}/resolve-escalation`, { action_taken: actionTaken, ...at(version) }),
  reassignHandoff: (id: string, to: string, reason: string, version: number) =>
    post(`/handoffs/${id}/reassign`, { to, reason, ...at(version) }),

  listQuestions: (handoffId: string) =>
    get<{ items: Question[] }>(`/handoffs/${handoffId}/questions`),
  askQuestion: (handoffId: string, text: string, factId?: string) =>
    post<Question>(`/handoffs/${handoffId}/questions`, { text, fact_id: factId }),

  listItems: (handoffId: string) => get<ItemCollection>(`/handoffs/${handoffId}/items`),
  updateItemStatus: (handoffId: string, itemId: string, status: ItemStatus, version: number) =>
    patch<HandoffItem>(`/handoffs/${handoffId}/items/${itemId}`, { status, ...at(version) }),
  // The version of the task as it stands on the page: somebody may have changed it since.
  decideItem: (handoffId: string, item: Versioned, decision: Decision, note?: string) =>
    post(`/handoffs/${handoffId}/items/${item.id}/decision`, {
      decision,
      note,
      ...at(item.version),
    }),
  replyItem: (handoffId: string, item: Versioned, note: string) =>
    post(`/handoffs/${handoffId}/items/${item.id}/reply`, { note, ...at(item.version) }),
  proposeItem: (handoffId: string, item: Versioned) =>
    post(`/handoffs/${handoffId}/items/${item.id}/propose`, at(item.version)),
  reassignItem: (handoffId: string, item: Versioned, to: string, reason: string) =>
    post(`/handoffs/${handoffId}/items/${item.id}/reassign`, { to, reason, ...at(item.version) }),
  myTasks: () => get<MyTasks>('/me/tasks'),

  startCheck: (handoffId: string) =>
    post<Check>(`/handoffs/${handoffId}/checks`, { timezone: browserTimeZone() }),
  getCheck: (checkId: string) => get<Check>(`/checks/${encodeURIComponent(checkId)}`),
  answerCheck: (checkId: string, questionId: string, answer: AnswerBody) =>
    post<CheckAnswer>(`/checks/${encodeURIComponent(checkId)}/answers`, {
      question_id: questionId,
      ...answer,
    }),
  reopenCheck: (checkId: string) => post<Check>(`/checks/${encodeURIComponent(checkId)}/reopen`),
  missedFacts: () => get<MissedFacts>('/me/missed-facts'),
}
