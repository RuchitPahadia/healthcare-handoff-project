import axios from 'axios'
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
  ReadinessCheck,
  SignupRequest,
  UpdateHandoffRequest,
  User,
  UserSummary,
} from '../types'
import { browserTimeZone } from '../utils/format'
import { lockedCheckId } from './errors'
import { clearSession, getToken } from './session'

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
    if (checkId) {
      leaveForCheck(checkId)
      // Never settles: nothing may run on with the old page.
      return new Promise<never>(() => {})
    }
    return Promise.reject(error)
  },
)

const get = <T>(url: string, params?: object) =>
  http.get<T>(url, { params }).then((res) => res.data)
const post = <T>(url: string, body: object = {}) => http.post<T>(url, body).then((res) => res.data)
const patch = <T>(url: string, body: object) => http.patch<T>(url, body).then((res) => res.data)

interface Paging {
  limit?: number
  offset?: number
}

// The version the user was looking at; the server refuses the write if it moved on.
const at = (version: number) => ({ expected_version: version })

export const api = {
  login: (data: LoginRequest) => post<LoginResponse>('/auth/login', data),
  signup: (data: SignupRequest) => post<User>('/auth/signup', data),
  me: () => get<User>('/auth/me'),
  // Both exist only in the demo on this computer; anywhere else they answer 404.
  demoPeople: () => get<{ items: DemoPerson[] }>('/demo/people'),
  demoSignIn: (email: string) => post<LoginResponse>('/demo/sign-in', { email }),
  listUsers: (params: Paging & { q?: string }) => get<Page<UserSummary>>('/users', params),

  listPatients: (params: Paging & { q?: string }) => get<Page<Patient>>('/patients', params),
  getPatient: (id: string) => get<Patient>(`/patients/${id}`),
  createPatient: (data: CreatePatientRequest) => post<Patient>('/patients', data),

  listHandoffs: (params: HandoffQuery) => get<HandoffList>('/handoffs', params),
  getHandoff: (id: string) => get<Handoff>(`/handoffs/${id}`),
  getHistory: (id: string) => get<History>(`/handoffs/${id}/history`),
  createHandoff: (data: CreateHandoffRequest) => post<Handoff>('/handoffs', data),
  updateHandoff: (id: string, data: UpdateHandoffRequest) =>
    patch<Handoff>(`/handoffs/${id}`, data),
  checkReadiness: (id: string) => post<ReadinessCheck>(`/handoffs/${id}/readiness-check`),
  submit: (id: string, acknowledgements: Acknowledgement[], version: number) =>
    post<Handoff>(`/handoffs/${id}/submit`, { acknowledgements, ...at(version) }),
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
  reassignHandoff: (id: string, to: string, reason: string) =>
    post(`/handoffs/${id}/reassign`, { to, reason }),

  listItems: (handoffId: string) => get<ItemCollection>(`/handoffs/${handoffId}/items`),
  addItem: (handoffId: string, data: CreateItemRequest) =>
    post<HandoffItem>(`/handoffs/${handoffId}/items`, data),
  updateItemStatus: (handoffId: string, itemId: string, status: ItemStatus, version: number) =>
    patch<HandoffItem>(`/handoffs/${handoffId}/items/${itemId}`, { status, ...at(version) }),
  /** The sender, while the handoff is a draft. `version` is the task's. */
  editItem: (
    handoffId: string,
    itemId: string,
    changes: Partial<CreateItemRequest>,
    version: number,
  ) =>
    patch<HandoffItem>(`/handoffs/${handoffId}/items/${itemId}`, {
      ...changes,
      ...at(version),
    }),
  decideItem: (handoffId: string, itemId: string, decision: Decision, note?: string) =>
    post(`/handoffs/${handoffId}/items/${itemId}/decision`, { decision, note }),
  replyItem: (handoffId: string, itemId: string, note: string) =>
    post(`/handoffs/${handoffId}/items/${itemId}/reply`, { note }),
  proposeItem: (handoffId: string, itemId: string) =>
    post(`/handoffs/${handoffId}/items/${itemId}/propose`),
  reassignItem: (handoffId: string, itemId: string, to: string, reason: string) =>
    post(`/handoffs/${handoffId}/items/${itemId}/reassign`, { to, reason }),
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
